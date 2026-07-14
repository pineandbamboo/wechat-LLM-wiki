from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Callable, Protocol

import httpx
from pydantic import ValidationError

from app.digest.models import DigestInput, DigestOutput, DigestProviderResult


class DigestProvider(Protocol):
    name: str
    model: str

    def configured(self) -> bool: ...

    async def digest(self, digest_input: DigestInput) -> DigestProviderResult: ...


class NullDigestProvider:
    name = "null"
    model = "null"

    def __init__(self, reason: str = "digest provider is not configured") -> None:
        self.reason = reason

    def configured(self) -> bool:
        return False

    async def digest(self, digest_input: DigestInput) -> DigestProviderResult:
        return DigestProviderResult(status="skipped", output=None, model=self.model, warnings=[self.reason])


class OpenAICompatibleDigestProvider:
    def __init__(
        self,
        *,
        name: str,
        api_key: str | None,
        base_url: str,
        model: str,
        timeout_seconds: int = 60,
        max_output_tokens: int = 6000,
        client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient,
    ) -> None:
        self.name = name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.client_factory = client_factory

    def configured(self) -> bool:
        return bool(self.api_key)

    async def digest(self, digest_input: DigestInput) -> DigestProviderResult:
        if not self.configured():
            return DigestProviderResult(
                status="skipped",
                output=None,
                model=self.model,
                warnings=[f"{self.name} API key is not configured"],
            )
        attempts = 2
        last_warning = f"{self.name} digest failed"
        for attempt in range(1, attempts + 1):
            result_or_warning = await self._digest_once(digest_input)
            if isinstance(result_or_warning, DigestProviderResult):
                return result_or_warning
            last_warning = result_or_warning
            if attempt < attempts:
                await asyncio.sleep(1.5 * attempt)
        return DigestProviderResult(
            status="warning",
            output=None,
            model=self.model,
            warnings=[f"{last_warning} (after {attempts} attempts)"],
        )

    async def _digest_once(self, digest_input: DigestInput) -> DigestProviderResult | str:
        """One model call. Returns a result on success, a warning string on
        any retryable failure (transport error, truncated/invalid JSON,
        empty content, schema mismatch)."""
        system = _system_prompt()
        if digest_input.skill_text:
            # user-maintained behavior rules (granularity gate, naming,
            # counterexamples); the JSON contract above stays code-owned
            system += "\n\n# Wiki skill rules (user-maintained)\n" + digest_input.skill_text
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": _user_prompt(digest_input)},
            ],
            "response_format": {"type": "json_object"},
            "stream": False,
            "max_tokens": self.max_output_tokens,
        }
        try:
            async with self.client_factory(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()
            content = _extract_message_content(response.json())
            if not content:
                return f"{self.name} returned empty digest content"
            data = json.loads(content)
            return DigestProviderResult(status="success", output=DigestOutput.model_validate(data), model=self.model)
        except json.JSONDecodeError as exc:
            return f"{self.name} returned invalid JSON: {exc}"
        except ValidationError as exc:
            return f"{self.name} JSON failed digest schema validation: {exc}"
        except Exception as exc:
            detail = _redact_secret(str(exc), self.api_key) or "no error detail"
            return f"{self.name} digest request failed: {type(exc).__name__}: {detail}"


class DeepSeekDigestProvider(OpenAICompatibleDigestProvider):
    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str,
        model: str,
        timeout_seconds: int = 60,
        max_output_tokens: int = 6000,
        client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient,
    ) -> None:
        super().__init__(
            name="deepseek",
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
            max_output_tokens=max_output_tokens,
            client_factory=client_factory,
        )


def _extract_message_content(payload: dict) -> str:
    choices = payload.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    return (message.get("content") or "").strip()


def _system_prompt() -> str:
    return """You produce strict json for an LLM Wiki digest.

Return exactly one JSON object with these fields:
{
  "summary": "short source-grounded summary",
  "key_points": [{"text": "point", "evidence": ["E1"]}],
  "tags": ["lowercase-tag"],
  "concept_candidates": [{"name": "Concept", "description": "why it matters", "evidence": ["E1"], "confidence": "low"}],
  "entity_candidates": [{"name": "Entity", "description": "what it is", "evidence": ["E1"], "confidence": "low"}],
  "related_questions": ["question"],
  "limitations": ["limitation"],
  "confidence_notes": ["confidence note"],
  "outline": [{"title": "Chapter or section", "summary": "one-line summary", "concepts": ["Concept"]}]
}

Rules:
- Every key_points, concept_candidates, and entity_candidates item must cite one or more evidence anchors.
- Use only anchors supplied by the user.
- Tags must be lowercase ASCII with letters, numbers, slash, or hyphen.
- Do not invent facts beyond the provided evidence.
- Keep all candidate confidence values low unless the user evidence itself explicitly justifies medium.
- For personal-writing sources, describe the author's position without treating it as external factual support.
- Focus on the backbone, not the surface: extract at most 6 concept_candidates and 4 entity_candidates per input, choosing only ideas central to the chapter's argument.
- Skip incidental characters, minor persons, one-off examples, place names and plot devices. In narratives and parables, include a character as an entity only when that character personifies a core concept of the work.
- Tags may be lowercase ASCII or Chinese; at most 8.
- "outline" is only for inputs that span multiple chapters/sections; return [] otherwise. Outline concepts must reuse concept_candidates names exactly.
"""


def _user_prompt(digest_input: DigestInput) -> str:
    source_identifier = Path(digest_input.source_path).name or "source"
    anchors = "\n".join(
        f"- {anchor.id} [{anchor.section}] {anchor.text}" for anchor in digest_input.evidence_anchors
    )
    return f"""Source identifier: {source_identifier}
Title: {digest_input.title}
Source type: {digest_input.source_type}
Personal writing: {digest_input.is_personal_writing}
Content SHA-256: {digest_input.content_sha256}

Evidence anchors:
{anchors or "- none"}

Digest this source into the required json object. Use the evidence anchors exactly as IDs.
"""


def _redact_secret(message: str, secret: str | None) -> str:
    redacted = message
    if secret:
        redacted = redacted.replace(secret, "[REDACTED]")
    redacted = re.sub(r"Bearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [REDACTED]", redacted)
    redacted = re.sub(r"(api[_-]?key=)[^&\s]+", r"\1[REDACTED]", redacted, flags=re.IGNORECASE)
    return redacted
