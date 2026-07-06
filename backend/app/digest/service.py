from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.digest.input import build_digest_input_from_markdown
from app.digest.models import DigestCandidate, DigestInput, DigestOutput, StructuredDigestCandidate
from app.digest.providers import DigestProvider
from app.digest.registry import build_digest_provider
from app.digest.validator import DigestValidator
from app.utils.slug import make_slug


@dataclass(frozen=True)
class DigestRunResult:
    status: str
    source_path: Path
    content_sha256: str
    model: str | None = None
    warnings: list[str] = field(default_factory=list)


class DigestService:
    def __init__(
        self,
        provider: DigestProvider | None = None,
        validator: DigestValidator | None = None,
    ) -> None:
        self.provider = provider or build_digest_provider()
        self.validator = validator or DigestValidator()

    async def digest_source_page(self, source_path: Path, *, force: bool = False) -> DigestRunResult:
        text = source_path.read_text(encoding="utf-8")
        frontmatter, body = _split_frontmatter(text)
        digest_input = build_digest_input_from_markdown(text, source_path=source_path.as_posix())

        if (
            not force
            and frontmatter.get("digest_status") == "success"
            and frontmatter.get("digest_content_sha256") == digest_input.content_sha256
        ):
            return DigestRunResult(
                status="unchanged",
                source_path=source_path,
                content_sha256=digest_input.content_sha256,
                model=frontmatter.get("digest_model"),
                warnings=[],
            )

        provider_result = await self.provider.digest(digest_input)
        warnings = list(provider_result.warnings)
        output = provider_result.output
        status = provider_result.status
        model = provider_result.model or getattr(self.provider, "model", None)
        structured_candidates: list[StructuredDigestCandidate] = []

        if output is not None:
            validation = self.validator.validate(
                output,
                valid_anchor_ids={anchor.id for anchor in digest_input.evidence_anchors},
                is_personal_writing=digest_input.is_personal_writing,
            )
            output = validation.output
            warnings.extend(validation.warnings)
            if output is not None:
                structured_candidates = _structured_candidates(
                    output,
                    digest_input=digest_input,
                    frontmatter=frontmatter,
                    model=model,
                    content_sha256=digest_input.content_sha256,
                )
                body = _apply_digest_sections(
                    body, output, digest_input, structured_candidates=structured_candidates
                )
                status = "success"
            else:
                status = "warning"

        frontmatter = _apply_digest_frontmatter(
            frontmatter,
            status=status,
            model=model,
            content_sha256=digest_input.content_sha256,
            warnings=warnings,
            output=output,
            digest_input=digest_input,
            structured_candidates=structured_candidates,
        )
        source_path.write_text(_join_frontmatter(frontmatter, body), encoding="utf-8")
        return DigestRunResult(
            status=status,
            source_path=source_path,
            content_sha256=digest_input.content_sha256,
            model=frontmatter.get("digest_model"),
            warnings=warnings,
        )


def _split_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) != 3:
        return {}, text
    try:
        return yaml.safe_load(parts[1]) or {}, parts[2].lstrip("\n")
    except yaml.YAMLError:
        return {}, text


def _join_frontmatter(frontmatter: dict, body: str) -> str:
    return "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body.lstrip("\n")


def _apply_digest_frontmatter(
    frontmatter: dict,
    *,
    status: str,
    model: str | None,
    content_sha256: str,
    warnings: list[str],
    output: DigestOutput | None,
    digest_input: DigestInput,
    structured_candidates: list[StructuredDigestCandidate],
) -> dict:
    data = dict(frontmatter)
    data["digest_status"] = status
    data["digest_model"] = model or "null"
    data["digest_content_sha256"] = content_sha256
    data["digest_generated_at"] = datetime.now(timezone.utc).isoformat()
    data["digest_warnings"] = warnings
    if digest_input.is_personal_writing:
        data["source_type"] = "personal-writing"
    if output is not None:
        existing_tags = data.get("tags") or []
        if not isinstance(existing_tags, list):
            existing_tags = [str(existing_tags)]
        merged_tags = []
        for tag in [*existing_tags, *output.tags]:
            if tag not in merged_tags:
                merged_tags.append(tag)
        data["tags"] = merged_tags
        data["ai_enrichment"] = {
            **(data.get("ai_enrichment") or {}),
            "digest": {
                "generated_by": "llm",
                "provider": "digest",
                "model": model or "unknown",
                "at": data["digest_generated_at"],
                "candidate_count": len(structured_candidates),
            },
        }
        data["digest_candidates"] = [
            candidate.model_dump(mode="json") for candidate in structured_candidates
        ]
    elif "digest_candidates" not in data:
        data["digest_candidates"] = []
    return data


def _structured_candidates(
    output: DigestOutput,
    *,
    digest_input: DigestInput,
    frontmatter: dict,
    model: str | None,
    content_sha256: str,
) -> list[StructuredDigestCandidate]:
    source_slug = str(frontmatter.get("slug") or Path(digest_input.source_path).stem)
    candidates: list[StructuredDigestCandidate] = []
    for index, candidate in enumerate(output.concept_candidates, start=1):
        candidates.append(
            _structured_candidate(
                candidate,
                kind="concept",
                candidate_id=f"{source_slug}:C{index}",
                digest_input=digest_input,
                model=model,
                content_sha256=content_sha256,
            )
        )
    for index, candidate in enumerate(output.entity_candidates, start=1):
        candidates.append(
            _structured_candidate(
                candidate,
                kind="entity",
                candidate_id=f"{source_slug}:E{index}",
                digest_input=digest_input,
                model=model,
                content_sha256=content_sha256,
            )
        )
    return candidates


def _structured_candidate(
    candidate: DigestCandidate,
    *,
    kind: str,
    candidate_id: str,
    digest_input: DigestInput,
    model: str | None,
    content_sha256: str,
) -> StructuredDigestCandidate:
    matched_slug = _matched_existing_slug(candidate.name, kind=kind, source_path=Path(digest_input.source_path))
    proposed_action = _proposed_action(
        kind=kind,
        matched_slug=matched_slug,
        is_personal_writing=digest_input.is_personal_writing,
    )
    return StructuredDigestCandidate(
        id=candidate_id,
        kind=kind,
        name=candidate.name,
        description=candidate.description,
        evidence=candidate.evidence,
        confidence=candidate.confidence if candidate.confidence in {"low", "medium", "high"} else "low",
        matched_slug=matched_slug,
        proposed_action=proposed_action,
        review_status="candidate",
        generated_by="llm",
        model=model or "unknown",
        content_sha256=content_sha256,
        external_fact_support=not digest_input.is_personal_writing,
    )


def _proposed_action(*, kind: str, matched_slug: str | None, is_personal_writing: bool) -> str:
    if is_personal_writing:
        return "skip"
    if kind == "concept":
        return "update_concept" if matched_slug else "create_concept"
    return "update_entity" if matched_slug else "create_entity"


def _matched_existing_slug(name: str, *, kind: str, source_path: Path) -> str | None:
    wiki_root = _wiki_root_for_source(source_path)
    if wiki_root is None:
        return None
    directory = wiki_root / ("concepts" if kind == "concept" else "entities")
    slug = make_slug(name)
    if slug and (directory / f"{slug}.md").exists():
        return slug
    return None


def _wiki_root_for_source(source_path: Path) -> Path | None:
    if source_path.parent.name == "sources" and source_path.parent.parent.name == "wiki":
        return source_path.parent.parent
    return None


def _apply_digest_sections(
    body: str,
    output: DigestOutput,
    digest_input: DigestInput,
    *,
    structured_candidates: list[StructuredDigestCandidate],
) -> str:
    concepts = [c for c in structured_candidates if c.kind == "concept"]
    entities = [c for c in structured_candidates if c.kind == "entity"]
    linkable = not digest_input.is_personal_writing
    body = _replace_section(body, "Summary", output.summary or "暂无摘要。")
    body = _replace_section(body, "Key Points", _format_points(output.key_points))
    body = _replace_section(body, "Concepts Extracted", _format_candidates(concepts, linkable=linkable))
    body = _replace_section(body, "Entities Extracted", _format_candidates(entities, linkable=linkable))
    body = _replace_section(body, "Evidence", _format_evidence(digest_input))
    body = _replace_section(body, "Limitations", _format_list(output.limitations, fallback="- 暂无。"))
    body = _replace_section(body, "Related Questions", _format_list(output.related_questions, fallback="- 暂无。"))
    body = _replace_section(body, "Confidence Notes", _format_list(output.confidence_notes, fallback="- 暂无。"))
    return body


def _replace_section(body: str, heading: str, replacement: str) -> str:
    marker = f"## {heading}"
    start = body.find(marker)
    if start == -1:
        return body.rstrip() + f"\n\n{marker}\n\n{replacement.rstrip()}\n"
    content_start = start + len(marker)
    next_start = body.find("\n## ", content_start)
    if next_start == -1:
        return body[:content_start].rstrip() + "\n\n" + replacement.rstrip() + "\n"
    return body[:content_start].rstrip() + "\n\n" + replacement.rstrip() + "\n" + body[next_start:]


def _format_points(points) -> str:
    if not points:
        return "- 暂无。"
    return "\n".join(f"- {point.text} (evidence: {', '.join(point.evidence)})" for point in points)


def _format_candidates(candidates: list[StructuredDigestCandidate], *, linkable: bool = True) -> str:
    if not candidates:
        return "- 暂无。"
    lines = []
    for candidate in candidates:
        description = f" - {candidate.description}" if candidate.description else ""
        lines.append(
            f"- {_candidate_label(candidate, linkable=linkable)} (candidate, confidence: {candidate.confidence})"
            f"{description} (evidence: {', '.join(candidate.evidence)})"
        )
    return "\n".join(lines)


def _candidate_label(candidate: StructuredDigestCandidate, *, linkable: bool) -> str:
    """Render a candidate as an Obsidian-style wikilink where possible.

    Matched candidates link to the existing page; unmatched ones link to the
    slug a safe-create would use, which Obsidian shows as an unresolved
    (ghost) node until the draft page lands. Personal-writing sources keep
    plain text so the author's own framing does not create knowledge-graph
    edges that look like external facts.
    """
    if not linkable:
        return candidate.name
    slug = candidate.matched_slug or make_slug(candidate.name, fallback="")
    if not slug:
        return candidate.name
    return f"[[{slug}|{candidate.name}]]"


def _format_list(items: list[str], *, fallback: str) -> str:
    if not items:
        return fallback
    return "\n".join(f"- {item}" for item in items)


def _format_evidence(digest_input: DigestInput) -> str:
    if not digest_input.evidence_anchors:
        return "- 暂无。"
    return "\n".join(
        f"- {anchor.id} [{anchor.section}] {anchor.text}" for anchor in digest_input.evidence_anchors
    )
