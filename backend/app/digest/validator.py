from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.digest.models import DigestCandidate, DigestEvidencePoint, DigestOutput, OutlineChapter


# Lowercase ASCII plus CJK; models digesting Chinese sources naturally emit
# Chinese tags and rejecting them only produced warning noise.
TAG_RE = re.compile(r"^[a-z0-9一-鿿][a-z0-9一-鿿/-]{0,63}$")


@dataclass(frozen=True)
class DigestValidationResult:
    output: DigestOutput | None
    warnings: list[str] = field(default_factory=list)


class DigestValidator:
    def validate(
        self,
        output: DigestOutput | None,
        *,
        valid_anchor_ids: set[str],
        is_personal_writing: bool,
    ) -> DigestValidationResult:
        if output is None:
            return DigestValidationResult(output=None, warnings=["digest output is empty"])

        warnings: list[str] = []
        summary = _limit(output.summary.strip(), 2000, "summary", warnings)
        tags = _clean_tags(output.tags, warnings)
        key_points = [
            point
            for point in (_clean_point(point, valid_anchor_ids, warnings, "key point") for point in output.key_points)
            if point is not None
        ]
        concepts = [
            candidate
            for candidate in (
                _clean_candidate(candidate, valid_anchor_ids, warnings, "concept")
                for candidate in output.concept_candidates
            )
            if candidate is not None
        ]
        entities = [
            candidate
            for candidate in (
                _clean_candidate(candidate, valid_anchor_ids, warnings, "entity")
                for candidate in output.entity_candidates
            )
            if candidate is not None
        ]
        related_questions = [_limit(q.strip(), 300, "related question", warnings) for q in output.related_questions if q.strip()]
        limitations = [_limit(item.strip(), 300, "limitation", warnings) for item in output.limitations if item.strip()]
        confidence_notes = [
            _limit(item.strip(), 300, "confidence note", warnings)
            for item in output.confidence_notes
            if item.strip()
        ]

        if is_personal_writing and (key_points or concepts or entities):
            warnings.append(
                "personal-writing source: digest candidates are review-only and must not count as external fact support"
            )

        return DigestValidationResult(
            output=DigestOutput(
                summary=summary,
                key_points=key_points,
                tags=tags,
                concept_candidates=concepts,
                entity_candidates=entities,
                related_questions=related_questions,
                limitations=limitations,
                confidence_notes=confidence_notes,
                outline=_clean_outline(output.outline, warnings),
            ),
            warnings=warnings,
        )


def _clean_outline(outline: list[OutlineChapter], warnings: list[str]) -> list[OutlineChapter]:
    clean: list[OutlineChapter] = []
    for chapter in outline[:60]:
        title = chapter.title.strip()
        if not title:
            continue
        clean.append(
            OutlineChapter(
                title=title[:200],
                summary=(chapter.summary or "").strip()[:300] or None,
                concepts=[name.strip() for name in chapter.concepts if name.strip()][:12],
            )
        )
    if len(outline) > 60:
        warnings.append("outline truncated to 60 chapters")
    return clean


def _clean_tags(tags: list[str], warnings: list[str]) -> list[str]:
    clean: list[str] = []
    seen = set()
    for tag in tags:
        value = tag.strip()
        if not value:
            continue
        if not TAG_RE.fullmatch(value):
            warnings.append(f"invalid tag skipped: {value}")
            continue
        if value in seen:
            warnings.append(f"duplicate tag skipped: {value}")
            continue
        seen.add(value)
        clean.append(value)
    return clean[:12]


def _clean_point(
    point: DigestEvidencePoint,
    valid_anchor_ids: set[str],
    warnings: list[str],
    label: str,
) -> DigestEvidencePoint | None:
    text = _limit(point.text.strip(), 500, label, warnings)
    evidence = _clean_evidence(point.evidence, valid_anchor_ids, warnings, label)
    if not text:
        return None
    if not evidence:
        warnings.append(f"{label} skipped because evidence is missing")
        return None
    return DigestEvidencePoint(text=text, evidence=evidence)


def _clean_candidate(
    candidate: DigestCandidate,
    valid_anchor_ids: set[str],
    warnings: list[str],
    label: str,
) -> DigestCandidate | None:
    name = _limit(candidate.name.strip(), 120, f"{label} name", warnings)
    description = _limit((candidate.description or "").strip(), 300, f"{label} description", warnings)
    evidence = _clean_evidence(candidate.evidence, valid_anchor_ids, warnings, label)
    if not name:
        return None
    if not evidence:
        warnings.append(f"{label} candidate skipped because evidence is missing: {name}")
        return None
    confidence = candidate.confidence if candidate.confidence in {"low", "medium", "high"} else "low"
    if confidence != "low":
        warnings.append(f"{label} candidate confidence downgraded to low: {name}")
        confidence = "low"
    return DigestCandidate(name=name, description=description or None, evidence=evidence, confidence=confidence)


def _clean_evidence(
    evidence: list[str],
    valid_anchor_ids: set[str],
    warnings: list[str],
    label: str,
) -> list[str]:
    clean: list[str] = []
    for anchor in evidence:
        if anchor not in valid_anchor_ids:
            warnings.append(f"{label} missing evidence anchor skipped: {anchor}")
            continue
        if anchor not in clean:
            clean.append(anchor)
    return clean


def _limit(value: str, max_length: int, label: str, warnings: list[str]) -> str:
    if len(value) <= max_length:
        return value
    warnings.append(f"{label} truncated to {max_length} characters")
    return value[:max_length].rstrip()
