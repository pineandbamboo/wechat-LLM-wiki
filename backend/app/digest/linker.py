"""Stage B semantic linker (docs/DIGEST_LAYER_REDESIGN.md §2/§4.1/§4.2/§4.7).

Turns concept/entity alignment into a closed-choice task: the model sees the
wiki namespace (slug + title + aliases + one-line definition) and must answer
EXISTING <slug> / NEW / DISCARD / CROSS_DOMAIN for each mention. The
2026-07-14 compliance probe measured perfect judgment (20/20, slug-in-list
100%) but unstable JSON (1/3 runs parseable), so this module runs at the
validate-and-retry tier: strict schema validation, N attempts, and on
exhaustion the caller falls back to the deterministic string matcher
(behavior identical to the pre-v3 pipeline).

Namespace isolation (§4.7): the injected namespace is scoped to the source's
domain (plus legacy pages without a domain). Other-domain pages appear only
in a separate cross-domain section when they exactly match a mention by
title/alias/slug, and the only decision allowed for them is CROSS_DOMAIN —
evidence never merges across domains, links may exist across domains.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal

import httpx
import yaml
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.digest.models import StructuredDigestCandidate
from app.digest.providers import OpenAICompatibleDigestProvider, _redact_secret
from app.utils.slug import make_slug
from app.wiki.domains import INBOX_DOMAIN, Domain, configured_domains, is_valid_domain

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------- namespace


@dataclass(frozen=True)
class NamespacePage:
    slug: str
    title: str
    aliases: list[str]
    kind: str  # "concept" | "entity"
    domain: str | None = None
    definition: str | None = None


_SENTENCE_END_RE = re.compile("[。！？.!?]")


def _first_definition_sentence(body: str, limit: int = 80) -> str | None:
    idx = body.find("## Definition")
    if idx == -1:
        return None
    section = body[idx + len("## Definition"):]
    next_heading = section.find("\n## ")
    if next_heading != -1:
        section = section[:next_heading]
    text = re.sub(r"\s+", " ", section).strip()
    if not text:
        return None
    match = _SENTENCE_END_RE.search(text)
    sentence = text[: match.end()] if match else text
    return sentence[:limit]


def load_namespace(wiki_root: Path) -> list[NamespacePage]:
    """All concept/entity pages, flat or nested under a domain directory."""
    pages: list[NamespacePage] = []
    for sub, kind in (("concepts", "concept"), ("entities", "entity")):
        directory = wiki_root / sub
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            if not text.startswith("---"):
                continue
            parts = text.split("---", 2)
            if len(parts) != 3:
                continue
            try:
                frontmatter = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError:
                continue
            aliases = frontmatter.get("aliases") or []
            if not isinstance(aliases, list):
                aliases = [str(aliases)]
            domain = frontmatter.get("domain")
            if not isinstance(domain, str) or not domain:
                domain = path.parent.name if path.parent != directory else None
            pages.append(
                NamespacePage(
                    slug=str(frontmatter.get("slug") or path.stem),
                    title=str(frontmatter.get("title") or path.stem),
                    aliases=[str(alias) for alias in aliases],
                    kind=kind,
                    domain=domain,
                    definition=_first_definition_sentence(parts[2]),
                )
            )
    return pages


# ---------------------------------------------------------------- shortlist


def _tokens(value: str) -> set[str]:
    slug = make_slug(value, fallback="")
    return {token for token in slug.split("-") if token}


def _page_token_pool(page: NamespacePage) -> set[str]:
    pool = set(page.slug.split("-"))
    pool |= _tokens(page.title)
    for alias in page.aliases:
        pool |= _tokens(alias)
    return {token for token in pool if token}


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower())


def _exact_hit(mention_name: str, page: NamespacePage) -> bool:
    mention_norm = _norm(mention_name)
    mention_slug = make_slug(mention_name, fallback="")
    values = [page.slug, page.title, *page.aliases]
    return any(_norm(value) == mention_norm for value in values) or page.slug == mention_slug


def shortlist(
    mention_names: list[str],
    pages: list[NamespacePage],
    cap: int | None = None,
) -> list[NamespacePage]:
    """Deterministic pre-filter (§4.1). At the current scale everything fits;
    past the cap keep the token/alias/pinyin-overlap top-N. make_slug
    transliterates Chinese, so pinyin overlap falls out of token overlap.
    Recall matters more than precision — ranking is the model's job."""
    cap = cap if cap is not None else settings.digest_link_namespace_cap
    if len(pages) <= cap:
        return list(pages)
    mention_token_sets = [_tokens(name) for name in mention_names]
    scored: list[tuple[float, NamespacePage]] = []
    for page in pages:
        pool = _page_token_pool(page)
        overlap = max((len(pool & tokens) for tokens in mention_token_sets), default=0)
        exact = any(_exact_hit(name, page) for name in mention_names)
        scored.append((overlap + (100 if exact else 0), page))
    scored.sort(key=lambda item: (-item[0], item[1].slug))
    kept = [page for score, page in scored[:cap]]
    # never drop an exact hit, whatever the cap
    for score, page in scored[cap:]:
        if score >= 100:
            kept.append(page)
    return kept


def cross_domain_hits(
    mention_names: list[str], other_domain_pages: list[NamespacePage]
) -> list[NamespacePage]:
    """§4.7: other-domain pages enter the prompt only on exact
    title/alias/slug match with a mention."""
    return [
        page
        for page in other_domain_pages
        if any(_exact_hit(name, page) for name in mention_names)
    ]


# ---------------------------------------------------------------- call schema


class LinkMention(BaseModel):
    name: str
    kind: Literal["concept", "entity"]
    description: str | None = None


class LinkAlignment(BaseModel):
    mention: str
    decision: Literal["existing", "new", "discard", "cross_domain"]
    slug: str | None = None
    canonical_name: str | None = None
    # Forced lightweight CoT (§4.2); dropped before anything is persisted.
    reason: str = ""


class LinkDomainGuess(BaseModel):
    domain: str
    confidence: Literal["high", "low"] = "low"


class _LinkModelOutput(BaseModel):
    alignments: list[LinkAlignment] = Field(default_factory=list)
    source_domain: LinkDomainGuess | None = None


@dataclass
class LinkResult:
    # keyed by the mention name exactly as submitted
    alignments: dict[str, LinkAlignment]
    source_domain: str | None = None
    warnings: list[str] = field(default_factory=list)


class _ClassifyItem(BaseModel):
    id: str
    domain: str
    confidence: Literal["high", "low"] = "low"


class _ClassifyOutput(BaseModel):
    items: list[_ClassifyItem] = Field(default_factory=list)


# ---------------------------------------------------------------- linker


_LINK_SYSTEM_PROMPT = """You are the linker of an LLM wiki. For each mention, decide:
- "existing": the mention refers to a page already in the NAMESPACE list
  (including translations and close synonyms). You MUST copy the slug EXACTLY from the list.
- "new": a reusable concept/entity genuinely absent from the lists.
- "discard": a claim, plot event, opinion or one-off example — not a reusable concept.
- "cross_domain": the mention matches a page in the CROSS-DOMAIN list (another knowledge
  domain). Copy that slug; its evidence must NOT be merged, only linked.

Return strict JSON, nothing else:
{"alignments": [{"mention": "...", "decision": "existing|new|discard|cross_domain",
"slug": "... (required iff decision is existing or cross_domain)",
"canonical_name": "... (optional, for new)", "reason": "one short sentence"}]}
Rules: slugs MUST come from the given lists verbatim; never invent slugs;
translations of a listed page are "existing", not "new"; answer every mention exactly once;
the "mention" field must repeat ONLY the mention text itself, never the hint after the dash."""

_DOMAIN_SUFFIX = """
Additionally classify the SOURCE into exactly one domain from the DOMAINS list.
Add a top-level field: "source_domain": {"domain": "<name from DOMAINS>",
"confidence": "high|low"}. Use "low" whenever unsure."""


class SemanticLinker:
    """One closed-choice model call with schema validation and retries.

    Mirrors OpenAICompatibleDigestProvider's transport/retry pattern; on
    retry exhaustion `link` returns None and the caller keeps the
    deterministic string-matching behavior (the pre-v3 status quo).
    """

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str,
        model: str,
        timeout_seconds: int = 60,
        attempts: int | None = None,
        max_output_tokens: int | None = None,
        client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.attempts = attempts if attempts is not None else settings.digest_link_attempts
        self.max_output_tokens = (
            max_output_tokens if max_output_tokens is not None else settings.digest_link_max_output_tokens
        )
        self.client_factory = client_factory

    def configured(self) -> bool:
        return bool(self.api_key)

    async def link(
        self,
        mentions: list[LinkMention],
        namespace: list[NamespacePage],
        *,
        cross_domain: list[NamespacePage] | None = None,
        classify_domain: bool = False,
        domains: list[Domain] | None = None,
        skill_text: str | None = None,
    ) -> LinkResult | None:
        """Align mentions against the namespace, batched at the size the
        compliance probe validated (a book's ~100 merged candidates in one
        call overflow max_tokens and truncate the JSON). Batches fail
        independently: a failed batch's mentions fall back to deterministic
        matching while the others keep their alignments. Returns None only
        when every batch failed (full fallback, pre-v3 behavior)."""
        if not self.configured() or not mentions:
            return None
        cross_domain = cross_domain or []
        domains = domains if domains is not None else configured_domains()
        skill_suffix = (
            "\n\n# Wiki skill rules (user-maintained)\n" + skill_text if skill_text else ""
        )
        batch_size = max(1, settings.digest_link_batch_size)
        merged: LinkResult | None = None
        for start in range(0, len(mentions), batch_size):
            batch = mentions[start : start + batch_size]
            # classify the source domain once, on the first batch
            classify = classify_domain and start == 0
            system = _LINK_SYSTEM_PROMPT + (_DOMAIN_SUFFIX if classify else "") + skill_suffix
            user = self._link_user_prompt(batch, namespace, cross_domain, classify, domains)
            output = await self._call_with_retries(system, user, _LinkModelOutput, task="link")
            if output is None:
                failed = ", ".join(mention.name for mention in batch)
                if merged is not None:
                    merged.warnings.append(f"link: batch failed after retries; deterministic fallback for: {failed}")
                elif start + batch_size < len(mentions):
                    merged = LinkResult(
                        alignments={},
                        warnings=[f"link: batch failed after retries; deterministic fallback for: {failed}"],
                    )
                continue
            result = self._validate(output, batch, namespace, cross_domain)
            if merged is None:
                merged = result
            else:
                merged.alignments.update(result.alignments)
                merged.warnings.extend(result.warnings)
                if merged.source_domain is None:
                    merged.source_domain = result.source_domain
        return merged

    async def classify_domains(self, items: list[dict], domains: list[Domain] | None = None) -> dict[str, tuple[str, str]]:
        """Closed-set domain classification for pages/sources without a
        domain. `items`: [{id, title, description}]. Returns
        {id: (domain, confidence)}; anything invalid or low-recall lands in
        inbox at the caller."""
        if not self.configured() or not items:
            return {}
        domains = domains if domains is not None else configured_domains()
        domain_lines = "\n".join(f"- {domain.name}: {domain.description}" for domain in domains)
        item_lines = "\n".join(
            f"- id: {item['id']} | title: {item.get('title', '')} | about: {str(item.get('description') or '')[:160]}"
            for item in items
        )
        system = (
            "You classify wiki pages into exactly one domain from a closed list. "
            'Return strict JSON: {"items": [{"id": "...", "domain": "<name from DOMAINS>", '
            '"confidence": "high|low"}]}. Use "low" whenever unsure. '
            "Answer every id exactly once; never invent domain names."
        )
        user = f"DOMAINS:\n{domain_lines}\n\nITEMS:\n{item_lines}"
        output = await self._call_with_retries(system, user, _ClassifyOutput, task="classify_domains")
        if output is None:
            return {}
        valid = {domain.name for domain in domains}
        results: dict[str, tuple[str, str]] = {}
        for item in output.items:
            domain = item.domain.strip().lower()
            if domain not in valid:
                domain, item.confidence = INBOX_DOMAIN, "low"
            results[item.id] = (domain, item.confidence)
        return results

    # ------------------------------------------------------------ internals

    def _link_user_prompt(
        self,
        mentions: list[LinkMention],
        namespace: list[NamespacePage],
        cross_domain: list[NamespacePage],
        classify_domain: bool,
        domains: list[Domain],
    ) -> str:
        def _page_line(page: NamespacePage) -> str:
            line = f"- {page.slug} | {page.title}"
            if page.aliases:
                line += f" | aliases: {', '.join(page.aliases)}"
            if page.definition:
                line += f" | {page.definition}"
            return line

        ns_lines = "\n".join(_page_line(page) for page in namespace) or "- (empty)"
        parts = [f"NAMESPACE ({len(namespace)} pages):\n{ns_lines}"]
        if cross_domain:
            cd_lines = "\n".join(
                _page_line(page) + f" | domain: {page.domain}" for page in cross_domain
            )
            parts.append(
                f"CROSS-DOMAIN exact-name matches (decision for these slugs may only be cross_domain):\n{cd_lines}"
            )
        if classify_domain:
            domain_lines = "\n".join(f"- {domain.name}: {domain.description}" for domain in domains)
            parts.append(f"DOMAINS:\n{domain_lines}")
        mention_lines = "\n".join(
            f"{index}. [{mention.kind}] {mention.name}"
            + (f" — {mention.description[:160]}" if mention.description else "")
            for index, mention in enumerate(mentions, start=1)
        )
        parts.append(f"Mentions to align:\n{mention_lines}")
        return "\n\n".join(parts)

    async def _call_with_retries(self, system: str, user: str, schema: type[BaseModel], *, task: str):
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "stream": False,
            "max_tokens": self.max_output_tokens,
        }
        for attempt in range(1, self.attempts + 1):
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
                choices = response.json().get("choices") or []
                content = ((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""
                if not content:
                    raise ValueError("empty model content")
                return schema.model_validate(json.loads(content))
            except (json.JSONDecodeError, ValidationError, ValueError, httpx.HTTPError, KeyError, IndexError) as exc:
                detail = _redact_secret(str(exc), self.api_key)
                logger.warning("%s attempt %s/%s failed: %s: %s", task, attempt, self.attempts, type(exc).__name__, detail)
                if attempt < self.attempts:
                    await asyncio.sleep(1.5 * attempt)
        return None

    def _validate(
        self,
        output: _LinkModelOutput,
        mentions: list[LinkMention],
        namespace: list[NamespacePage],
        cross_domain: list[NamespacePage],
    ) -> LinkResult:
        """§4.2 validation: an `existing` slug outside the namespace list is
        downgraded to `new`; a `cross_domain` slug outside the cross-domain
        list is downgraded to `new`. Near-dup handling for `new` is the
        planner's deterministic job (it needs live page state)."""
        namespace_slugs = {page.slug for page in namespace}
        cross_slugs = {page.slug for page in cross_domain}
        warnings: list[str] = []
        alignments: dict[str, LinkAlignment] = {}
        expected = {mention.name for mention in mentions}
        for alignment in output.alignments:
            name = alignment.mention.strip()
            if name not in expected:
                # models sometimes echo the whole prompt line ("name — hint");
                # recover the name instead of dropping the judgment
                recovered = name.split(" — ", 1)[0].strip()
                if recovered in expected:
                    name = recovered
                else:
                    warnings.append(f"link: ignoring alignment for unknown mention {name!r}")
                    continue
            if alignment.decision == "existing" and alignment.slug not in namespace_slugs:
                if alignment.slug in cross_slugs:
                    alignment = alignment.model_copy(update={"decision": "cross_domain"})
                else:
                    warnings.append(
                        f"link: {name!r} chose slug {alignment.slug!r} outside the namespace; downgraded to new"
                    )
                    alignment = alignment.model_copy(update={"decision": "new", "slug": None})
            elif alignment.decision == "cross_domain" and alignment.slug not in cross_slugs:
                warnings.append(
                    f"link: {name!r} chose cross-domain slug {alignment.slug!r} outside the given list; downgraded to new"
                )
                alignment = alignment.model_copy(update={"decision": "new", "slug": None})
            alignments[name] = alignment
        missing = expected - set(alignments)
        if missing:
            warnings.append(
                "link: no alignment returned for: " + ", ".join(sorted(missing)) + " (deterministic fallback)"
            )
        source_domain: str | None = None
        if output.source_domain is not None:
            guessed = output.source_domain.domain.strip().lower()
            if not is_valid_domain(guessed):
                warnings.append(f"link: invalid source domain {guessed!r}; routed to inbox")
                source_domain = INBOX_DOMAIN
            elif output.source_domain.confidence != "high":
                warnings.append(f"link: low-confidence domain {guessed!r}; routed to inbox")
                source_domain = INBOX_DOMAIN
            else:
                source_domain = guessed
        return LinkResult(alignments=alignments, source_domain=source_domain, warnings=warnings)


# ---------------------------------------------------------------- application


def build_semantic_linker(provider: object) -> SemanticLinker | None:
    """The linker deliberately borrows the digest provider's credentials and
    model (§3: the tiered-model override is optional, default = main model).
    Anything that is not a configured OpenAI-compatible provider (null
    provider, test fakes) yields no linker, so the pipeline degrades to the
    deterministic matcher exactly as before v3."""
    if not settings.digest_link_enabled:
        return None
    if isinstance(provider, OpenAICompatibleDigestProvider) and provider.configured():
        return SemanticLinker(
            api_key=provider.api_key,
            base_url=provider.base_url,
            model=provider.model,
            timeout_seconds=provider.timeout_seconds,
        )
    return None


def mentions_from_candidates(candidates: list[StructuredDigestCandidate]) -> list[LinkMention]:
    return [
        LinkMention(name=candidate.name, kind=candidate.kind, description=candidate.description)
        for candidate in candidates
    ]


def apply_alignments(
    candidates: list[StructuredDigestCandidate],
    result: LinkResult,
) -> tuple[list[StructuredDigestCandidate], dict[str, dict]]:
    """Fold validated link decisions back into the structured candidates
    (reusing the existing matched_slug / proposed_action fields — the
    candidate schema is unchanged) and produce the frontmatter `digest_link`
    alignment map keyed by candidate id. `reason` is dropped here by design.

    cross_domain surfaces as needs_user_merge + matched_slug so the review
    console shows it; the planner turns it into a plan-only
    propose_cross_domain_link action."""
    refined: list[StructuredDigestCandidate] = []
    meta: dict[str, dict] = {}
    for candidate in candidates:
        alignment = result.alignments.get(candidate.name)
        if alignment is None or candidate.proposed_action == "skip":
            refined.append(candidate)
            continue
        if alignment.decision == "existing":
            update = {
                "matched_slug": alignment.slug,
                "proposed_action": "update_concept" if candidate.kind == "concept" else "update_entity",
            }
        elif alignment.decision == "new":
            update = {
                "matched_slug": None,
                "proposed_action": "create_concept" if candidate.kind == "concept" else "create_entity",
            }
        elif alignment.decision == "discard":
            update = {"matched_slug": None, "proposed_action": "skip"}
        else:  # cross_domain
            update = {"matched_slug": alignment.slug, "proposed_action": "needs_user_merge"}
        refined.append(candidate.model_copy(update=update))
        meta[candidate.id] = {"decision": alignment.decision, "slug": alignment.slug}
    return refined, meta


def link_meta_frontmatter(model: str, alignments: dict[str, dict], *, status: str = "success") -> dict:
    return {
        "model": model,
        "at": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "alignments": alignments,
    }
