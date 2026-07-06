from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.core.config import settings
from app.utils.slug import make_slug


GENERIC_TERMS = {
    "ai",
    "article",
    "content",
    "data",
    "knowledge",
    "llm",
    "method",
    "model",
    "page",
    "source",
    "system",
    "tool",
    "内容",
    "方法",
    "工具",
    "数据",
    "模型",
    "知识",
    "系统",
}


@dataclass(frozen=True)
class WikiPageRef:
    slug: str
    title: str
    aliases: list[str]
    path: Path


@dataclass(frozen=True)
class ConceptEntityPlanAction:
    candidate_id: str
    action: str
    target_slug: str | None
    reason: str
    evidence: list[str]
    requires_confirmation: bool
    kind: str
    candidate_name: str
    description: str | None
    source_slug: str
    source_path: str
    source_title: str = ""
    group: int | None = None

    def to_dict(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "action": self.action,
            "target_slug": self.target_slug,
            "reason": self.reason,
            "evidence": self.evidence,
            "requires_confirmation": self.requires_confirmation,
            "kind": self.kind,
            "candidate_name": self.candidate_name,
            "description": self.description,
            "source_slug": self.source_slug,
            "source_path": self.source_path,
            "source_title": self.source_title,
            "group": self.group,
        }


@dataclass(frozen=True)
class ConceptEntityPlan:
    source_slug: str
    source_path: Path
    created_at: str
    content_sha256: str
    actions: list[ConceptEntityPlanAction] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "source_slug": self.source_slug,
            "source_path": self.source_path.as_posix(),
            "created_at": self.created_at,
            "content_sha256": self.content_sha256,
            "actions": [action.to_dict() for action in self.actions],
        }


@dataclass(frozen=True)
class SafeCreateResult:
    created_paths: list[Path] = field(default_factory=list)
    skipped_actions: list[ConceptEntityPlanAction] = field(default_factory=list)


class ConceptEntityPlanner:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or settings.knowledge_base_root
        self.wiki = self.root / "wiki"

    def plan_source(self, source_path: Path | str) -> ConceptEntityPlan:
        source = self._resolve_source(source_path)
        frontmatter, _ = _read_markdown(source)
        source_slug = str(frontmatter.get("slug") or source.stem)
        candidates = frontmatter.get("digest_candidates") or []
        actions = [
            self._plan_candidate(candidate, source=source, source_frontmatter=frontmatter, source_slug=source_slug)
            for candidate in candidates
            if isinstance(candidate, dict)
        ]
        return ConceptEntityPlan(
            source_slug=source_slug,
            source_path=source,
            created_at=datetime.now(timezone.utc).isoformat(),
            content_sha256=str(frontmatter.get("digest_content_sha256") or frontmatter.get("content_sha256") or ""),
            actions=actions,
        )

    def apply_safe_creates(self, plan: ConceptEntityPlan) -> SafeCreateResult:
        self._ensure_structure()
        related_map = _co_extracted_related(plan)
        created: list[Path] = []
        skipped: list[ConceptEntityPlanAction] = []
        for action in plan.actions:
            if action.action not in {"create_concept", "create_entity"} or action.requires_confirmation:
                skipped.append(action)
                continue
            if not action.evidence:
                skipped.append(action)
                continue
            target = self._target_path(action)
            if target.exists():
                skipped.append(action)
                continue
            target.write_text(
                _candidate_page(action, related=related_map.get(action.candidate_id, [])),
                encoding="utf-8",
            )
            created.append(target)
            self._update_index(action)
        if created:
            self._append_log(
                "safe_create",
                "completed",
                f"source={plan.source_slug} created={len(created)}",
            )
        return SafeCreateResult(created_paths=created, skipped_actions=skipped)

    def save_plan(self, plan: ConceptEntityPlan) -> Path:
        outputs = self.root / "outputs"
        outputs.mkdir(parents=True, exist_ok=True)
        path = outputs / f"concept-entity-plan-{plan.source_slug}-{datetime.now().strftime('%Y-%m-%d')}.json"
        path.write_text(json.dumps(plan.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        self._append_log("plan", "completed", f"source={plan.source_slug} output={path.as_posix()}")
        return path

    def _plan_candidate(self, candidate: dict, *, source: Path, source_frontmatter: dict, source_slug: str) -> ConceptEntityPlanAction:
        kind = str(candidate.get("kind") or "")
        name = str(candidate.get("name") or "").strip()
        candidate_id = str(candidate.get("id") or f"{source_slug}:unknown")
        evidence = [str(item) for item in candidate.get("evidence") or [] if str(item).strip()]
        description = candidate.get("description")
        base = {
            "candidate_id": candidate_id,
            "evidence": evidence,
            "kind": kind,
            "candidate_name": name,
            "description": str(description) if description else None,
            "source_slug": source_slug,
            "source_path": source.as_posix(),
            "source_title": str(source_frontmatter.get("title") or source_slug),
            "group": candidate.get("group") if isinstance(candidate.get("group"), int) else None,
        }
        if kind not in {"concept", "entity"}:
            return ConceptEntityPlanAction(
                **base,
                action="skip",
                target_slug=None,
                reason=f"unsupported candidate kind: {kind}",
                requires_confirmation=False,
            )
        if source_frontmatter.get("source_type") == "personal-writing" or candidate.get("external_fact_support") is False:
            return ConceptEntityPlanAction(
                **base,
                action="skip",
                target_slug=None,
                reason="personal-writing candidate is review-only and not external fact support",
                requires_confirmation=False,
            )
        if candidate.get("review_status", "candidate") != "candidate":
            return ConceptEntityPlanAction(
                **base,
                action="skip",
                target_slug=None,
                reason=f"candidate review_status is {candidate.get('review_status')}",
                requires_confirmation=False,
            )
        if not name:
            return ConceptEntityPlanAction(
                **base,
                action="skip",
                target_slug=None,
                reason="candidate name is missing",
                requires_confirmation=False,
            )
        if not evidence:
            return ConceptEntityPlanAction(
                **base,
                action="skip",
                target_slug=None,
                reason="candidate evidence is missing",
                requires_confirmation=False,
            )
        if _is_generic_name(name):
            return ConceptEntityPlanAction(
                **base,
                action="skip",
                target_slug=None,
                reason=f"generic candidate name: {name}",
                requires_confirmation=False,
            )

        pages = self._load_pages(kind)
        exact = _find_exact_match(name, pages)
        if exact is not None:
            return ConceptEntityPlanAction(
                **base,
                action="update_concept" if kind == "concept" else "update_entity",
                target_slug=exact.slug,
                reason="candidate matches an existing page slug, title, or alias",
                requires_confirmation=False,
            )
        near = _find_near_duplicate(name, pages)
        if near is not None:
            return ConceptEntityPlanAction(
                **base,
                action="needs_user_merge",
                target_slug=near.slug,
                reason="candidate is near an existing page and requires merge/dedup review",
                requires_confirmation=True,
            )
        target_slug = make_slug(name)
        return ConceptEntityPlanAction(
            **base,
            action="create_concept" if kind == "concept" else "create_entity",
            target_slug=target_slug,
            reason="new evidence-backed candidate with no existing exact or near match",
            requires_confirmation=False,
        )

    def _resolve_source(self, source_path: Path | str) -> Path:
        source = Path(source_path)
        if not source.is_absolute():
            source = self.wiki / "sources" / source
        if source.suffix != ".md":
            source = source.with_suffix(".md")
        if not source.exists():
            raise FileNotFoundError(f"source page not found: {source}")
        return source

    def _load_pages(self, kind: str) -> list[WikiPageRef]:
        directory = self.wiki / ("concepts" if kind == "concept" else "entities")
        pages: list[WikiPageRef] = []
        if not directory.exists():
            return pages
        for path in sorted(directory.glob("*.md")):
            frontmatter, _ = _read_markdown(path)
            aliases = frontmatter.get("aliases") or []
            if not isinstance(aliases, list):
                aliases = [str(aliases)]
            pages.append(
                WikiPageRef(
                    slug=str(frontmatter.get("slug") or path.stem),
                    title=str(frontmatter.get("title") or path.stem),
                    aliases=[str(alias) for alias in aliases],
                    path=path,
                )
            )
        return pages

    def _target_path(self, action: ConceptEntityPlanAction) -> Path:
        directory = self.wiki / ("concepts" if action.kind == "concept" else "entities")
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{action.target_slug}.md"

    def _ensure_structure(self) -> None:
        for path in [self.wiki / "concepts", self.wiki / "entities", self.root / "outputs"]:
            path.mkdir(parents=True, exist_ok=True)
        index = self.wiki / "index.md"
        if not index.exists():
            index.write_text(
                "---\ntype: system-index\ngraph-excluded: true\n---\n"
                "# Index\n\n"
                "This index tracks recent sources, reviewed concepts, candidate entities, and synthesis outputs for the local LLM Wiki.\n\n"
                "## Recent Sources\n\n## Key Concepts\n\n## Key Entities\n\n## Recent Synthesis\n",
                encoding="utf-8",
            )
        log = self.wiki / "log.md"
        if not log.exists():
            log.write_text("---\ntype: system-log\ngraph-excluded: true\n---\n# Log\n", encoding="utf-8")

    def _update_index(self, action: ConceptEntityPlanAction) -> None:
        index = self.wiki / "index.md"
        text = index.read_text(encoding="utf-8")
        heading = "## Key Concepts" if action.kind == "concept" else "## Key Entities"
        entry = f"- [[{action.target_slug}|{action.candidate_name}]]"
        if entry in text:
            return
        if heading not in text:
            text = text.rstrip() + f"\n\n{heading}\n\n{entry}\n"
        else:
            text = text.replace(f"{heading}\n", f"{heading}\n\n{entry}\n", 1)
        index.write_text(text, encoding="utf-8")

    def _append_log(self, op: str, status: str, message: str) -> None:
        self._ensure_structure()
        log = self.wiki / "log.md"
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with log.open("a", encoding="utf-8") as handle:
            handle.write(f"\n{now} | {op} | system | {status} | {message}\n")


def _co_extracted_related(plan: ConceptEntityPlan) -> dict[str, list[tuple[str, str]]]:
    """Map candidate_id -> co-extracted siblings [(slug, name)].

    Siblings share the same chunk (``group``) in a deep digest, i.e. they
    were discussed in the same chapter — a deterministic, evidence-adjacent
    relation that gives the graph its mesh without extra LLM calls.
    """
    linkable = [
        action
        for action in plan.actions
        if action.group is not None
        and action.target_slug
        and action.action in {"create_concept", "create_entity", "update_concept", "update_entity"}
    ]
    by_group: dict[int, list[ConceptEntityPlanAction]] = {}
    for action in linkable:
        by_group.setdefault(action.group, []).append(action)
    related: dict[str, list[tuple[str, str]]] = {}
    for group_actions in by_group.values():
        for action in group_actions:
            siblings = [
                (other.target_slug, other.candidate_name)
                for other in group_actions
                if other.candidate_id != action.candidate_id and other.target_slug
            ][:8]
            if siblings:
                related[action.candidate_id] = siblings
    return related


def _candidate_page(action: ConceptEntityPlanAction, related: list[tuple[str, str]] | None = None) -> str:
    today = datetime.now(timezone.utc).date().isoformat()
    supporting_source = {
        "source_slug": action.source_slug,
        "candidate_id": action.candidate_id,
        "evidence": action.evidence,
    }
    aliases = [action.candidate_name] if action.candidate_name != action.target_slug else []
    if action.kind == "concept":
        frontmatter = {
            "type": "concept",
            "title": action.candidate_name,
            "slug": action.target_slug,
            "aliases": aliases,
            "date": today,
            "updated": today,
            "source_count": 1,
            "confidence": "low",
            "domain_volatility": "medium",
            "last_reviewed": None,
            "tags": ["concept"],
            "generated_by": "llm",
            "review_status": "candidate",
            "supporting_sources": [supporting_source],
        }
    else:
        frontmatter = {
            "type": "entity",
            "title": action.candidate_name,
            "slug": action.target_slug,
            "aliases": aliases,
            "entity_type": "unknown",
            "date": today,
            "updated": today,
            "source_count": 1,
            "confidence": "low",
            "tags": ["entity"],
            "generated_by": "llm",
            "review_status": "candidate",
            "supporting_sources": [supporting_source],
        }
    description = action.description or "待审阅。"
    related_section = ""
    if related:
        links = "\n".join(f"- [[{slug}|{name}]]（同章节共同提取，低置信）" for slug, name in related)
        related_section = f"""
## Related Concepts

{links}
"""
    body = f"""# {action.candidate_name}

## Definition

{description}

## Source Evidence

- Source: [[{action.source_slug}|{action.source_title or action.source_slug}]]
- Candidate: `{action.candidate_id}`
- Evidence anchors: {", ".join(action.evidence)}
{related_section}
## Review Notes

This page was created by the P2.1 safe-create workflow as a low-confidence draft. It must remain reviewable, source-grounded, and must not be promoted, merged, or renamed without an explicit plan and user confirmation.
"""
    return (
        "---\n"
        + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n"
        + body
    )


def _read_markdown(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) != 3:
        return {}, text
    return yaml.safe_load(parts[1]) or {}, parts[2].lstrip("\n")


def _find_exact_match(name: str, pages: list[WikiPageRef]) -> WikiPageRef | None:
    candidate_norm = _norm(name)
    candidate_slug = make_slug(name)
    for page in pages:
        values = [page.slug, page.title, *page.aliases]
        if any(_norm(value) == candidate_norm for value in values):
            return page
        if page.slug == candidate_slug:
            return page
    return None


def _find_near_duplicate(name: str, pages: list[WikiPageRef]) -> WikiPageRef | None:
    candidate_tokens = _tokens(name)
    for page in pages:
        values = [page.slug.replace("-", " "), page.title, *page.aliases]
        for value in values:
            page_tokens = _tokens(value)
            if len(candidate_tokens & page_tokens) >= 2 and (
                page_tokens <= candidate_tokens or candidate_tokens <= page_tokens
            ):
                return page
    return None


def _is_generic_name(name: str) -> bool:
    tokens = _tokens(name)
    normalized = _norm(name)
    return not tokens or normalized in GENERIC_TERMS or (len(tokens) == 1 and next(iter(tokens)) in GENERIC_TERMS)


def _tokens(value: str) -> set[str]:
    slug = make_slug(value)
    if not slug:
        return set()
    return {token for token in slug.split("-") if token}


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower())
