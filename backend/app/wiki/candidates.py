from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.core.config import settings
from app.utils.slug import make_slug
from app.wiki.domains import INBOX_DOMAIN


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
    # None for legacy flat pages; otherwise the <domain>/ subdirectory or
    # frontmatter `domain:` value (§4.7 domain layer).
    domain: str | None = None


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
    # Domain the action operates in (source page's domain for creates).
    # None keeps the legacy flat layout.
    domain: str | None = None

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
            "domain": self.domain,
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
    updated_paths: list[Path] = field(default_factory=list)
    skipped_actions: list[ConceptEntityPlanAction] = field(default_factory=list)


class ConceptEntityPlanner:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or settings.knowledge_base_root
        self.wiki = self.root / "wiki"

    def plan_source(self, source_path: Path | str) -> ConceptEntityPlan:
        source = self._resolve_source(source_path)
        frontmatter, _ = _read_markdown(source)
        source_slug = str(frontmatter.get("slug") or source.stem)
        source_domain = frontmatter.get("domain")
        source_domain = source_domain if isinstance(source_domain, str) and source_domain else None
        # Stage B output (semantic linker, digest-time): a per-candidate-id
        # decision map. Every decision is revalidated here against the live
        # wiki state before it is trusted.
        link_info = frontmatter.get("digest_link")
        alignments = link_info.get("alignments") if isinstance(link_info, dict) else None
        alignments = alignments if isinstance(alignments, dict) else {}
        candidates = frontmatter.get("digest_candidates") or []
        actions = [
            self._plan_candidate(
                candidate,
                source=source,
                source_frontmatter=frontmatter,
                source_slug=source_slug,
                source_domain=source_domain,
                link_alignment=alignments.get(str(candidate.get("id"))),
            )
            for candidate in candidates
            if isinstance(candidate, dict)
        ]
        # Plan-only recommendation: never applied by apply_safe_creates.
        actions = actions + self._propose_confidence_promotions(actions)
        return ConceptEntityPlan(
            source_slug=source_slug,
            source_path=source,
            created_at=datetime.now(timezone.utc).isoformat(),
            content_sha256=str(frontmatter.get("digest_content_sha256") or frontmatter.get("content_sha256") or ""),
            actions=actions,
        )

    def apply_safe_creates(self, plan: ConceptEntityPlan) -> SafeCreateResult:
        """Apply the deterministic, no-confirmation-required subset of a plan.

        create_concept/create_entity: safe-create a new low-confidence stub
        (unchanged P2.1 behavior). update_concept/update_entity: apply the
        P-D3.0 deterministic increment (see `_apply_update`). Everything else
        (needs_user_merge, propose_confidence_promotion, skip, ...) is left
        for a human and always lands in `skipped_actions`.
        """
        self._ensure_structure()
        created: list[Path] = []
        updated: list[Path] = []
        skipped: list[ConceptEntityPlanAction] = []
        for action in plan.actions:
            if action.action in {"create_concept", "create_entity"}:
                if action.requires_confirmation or not action.evidence:
                    skipped.append(action)
                    continue
                # slugs are unique across the whole library, domain dirs
                # included, so the existence check must search all of them
                if self._resolve_page_path(action.kind, action.target_slug or "").exists():
                    skipped.append(action)
                    continue
                target = self._target_path(action)
                target.write_text(_candidate_page(action), encoding="utf-8")
                created.append(target)
                self._update_index(
                    kind=action.kind,
                    target_slug=action.target_slug,
                    title=action.candidate_name,
                    description=action.description,
                    domain=action.domain,
                )
            elif action.action in {"update_concept", "update_entity"}:
                target = self._apply_update(action)
                if target is None:
                    skipped.append(action)
                else:
                    updated.append(target)
            else:
                skipped.append(action)
        if created:
            self._append_log(
                "safe_create",
                "completed",
                f"source={plan.source_slug} created={len(created)}",
            )
        if updated:
            self._append_log(
                "safe_update",
                "completed",
                f"source={plan.source_slug} updated={len(updated)}",
            )
        return SafeCreateResult(created_paths=created, updated_paths=updated, skipped_actions=skipped)

    def _apply_update(self, action: ConceptEntityPlanAction) -> Path | None:
        """Apply one update_concept/update_entity action as a deterministic,
        idempotent increment:

        - append `{source_slug, candidate_id, evidence}` to `supporting_sources`
          unless that exact (source_slug, candidate_id) pair is already recorded;
        - recompute `source_count` as the distinct `source_slug` count;
        - refresh `updated` to today (UTC date);
        - append one line to the body's `## Source Evidence` section unless
          `candidate_id` already appears in the body.

        Never touches `confidence` or the `## Definition` body. Returns the
        target path if anything changed, otherwise None (fully idempotent
        no-op: nothing is written). Also returns None if the target page
        does not exist (same "skip, keep the plan-time reason" convention
        as the create path).
        """
        if not action.target_slug:
            return None
        # resolve, don't construct: the target may live in a domain subdir
        # that differs from the source's domain (legacy flat pages included)
        target = self._resolve_page_path(action.kind, action.target_slug)
        if not target.exists():
            return None
        frontmatter, body = _read_markdown(target)
        supporting = frontmatter.get("supporting_sources")
        if not isinstance(supporting, list):
            supporting = []
        already_recorded = _has_recorded_supporting_source(supporting, action.source_slug, action.candidate_id)
        already_in_body = action.candidate_id in body
        if already_recorded and already_in_body:
            return None
        if not already_recorded:
            supporting = [
                *supporting,
                {
                    "source_slug": action.source_slug,
                    "candidate_id": action.candidate_id,
                    "evidence": list(action.evidence),
                },
            ]
        distinct_sources = {
            str(entry.get("source_slug"))
            for entry in supporting
            if isinstance(entry, dict) and entry.get("source_slug")
        }
        frontmatter["supporting_sources"] = supporting
        frontmatter["source_count"] = len(distinct_sources)
        frontmatter["updated"] = datetime.now(timezone.utc).date().isoformat()
        new_body = body
        if not already_in_body:
            new_body = _append_line_to_section(body, "## Source Evidence", _source_evidence_line(action))
        target.write_text(_serialize_page(frontmatter, new_body), encoding="utf-8")
        page_domain = frontmatter.get("domain")
        self._update_index(
            kind=action.kind,
            target_slug=action.target_slug,
            title=str(frontmatter.get("title") or action.target_slug),
            description=action.description,
            domain=page_domain if isinstance(page_domain, str) and page_domain else None,
        )
        return target

    def preview_update(self, action: ConceptEntityPlanAction) -> tuple[Path, bool]:
        """Read-only counterpart of `_apply_update` for --dry-run callers
        (see scripts/wiki_repair.py). Never writes. Returns
        (target_path, would_change)."""
        target = self._resolve_page_path(action.kind, action.target_slug or "")
        if not action.target_slug or not target.exists():
            return target, False
        frontmatter, body = _read_markdown(target)
        already_recorded = _has_recorded_supporting_source(
            frontmatter.get("supporting_sources"), action.source_slug, action.candidate_id
        )
        already_in_body = action.candidate_id in body
        return target, not (already_recorded and already_in_body)

    def save_plan(self, plan: ConceptEntityPlan) -> Path:
        outputs = self.root / "outputs"
        outputs.mkdir(parents=True, exist_ok=True)
        path = outputs / f"concept-entity-plan-{plan.source_slug}-{datetime.now().strftime('%Y-%m-%d')}.json"
        path.write_text(json.dumps(plan.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        self._append_log("plan", "completed", f"source={plan.source_slug} output={path.as_posix()}")
        return path

    def _plan_candidate(
        self,
        candidate: dict,
        *,
        source: Path,
        source_frontmatter: dict,
        source_slug: str,
        source_domain: str | None = None,
        link_alignment: dict | None = None,
    ) -> ConceptEntityPlanAction:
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
            "domain": source_domain,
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
        # Evidence never merges across domains (§4.7): pages from another
        # domain are excluded from update/near-dup matching and can only
        # yield a plan-only cross-domain link proposal. inbox is "not yet
        # routed", not a real domain: an inbox source matches against the
        # whole library (otherwise it would re-create duplicates of pages it
        # cannot see), while its creates still land quarantined in inbox/.
        def _same_domain(page: WikiPageRef) -> bool:
            if source_domain is None or source_domain == INBOX_DOMAIN:
                return True
            return page.domain is None or page.domain == source_domain

        in_domain = [page for page in pages if _same_domain(page)]
        out_domain = [page for page in pages if not _same_domain(page)]

        # Semantic linker decision (Stage B), revalidated against live state.
        decision = str(link_alignment.get("decision") or "") if isinstance(link_alignment, dict) else ""
        aligned_slug = str(link_alignment.get("slug") or "") if isinstance(link_alignment, dict) else ""
        if decision == "discard":
            return ConceptEntityPlanAction(
                **base,
                action="skip",
                target_slug=None,
                reason="semantic linker discarded the mention (claim/plot/one-off, not a reusable page)",
                requires_confirmation=False,
            )
        if decision in {"existing", "cross_domain"} and aligned_slug:
            aligned = next((page for page in pages if page.slug == aligned_slug), None)
            if aligned is not None and _same_domain(aligned):
                return ConceptEntityPlanAction(
                    **base,
                    action="update_concept" if kind == "concept" else "update_entity",
                    target_slug=aligned.slug,
                    reason="semantic linker aligned the candidate to an existing page",
                    requires_confirmation=False,
                )
            if aligned is not None:
                return self._cross_domain_action(base, aligned)
            # aligned page no longer exists: fall through to the
            # deterministic matcher below

        exact = _find_exact_match(name, in_domain)
        if exact is not None:
            return ConceptEntityPlanAction(
                **base,
                action="update_concept" if kind == "concept" else "update_entity",
                target_slug=exact.slug,
                reason="candidate matches an existing page slug, title, or alias",
                requires_confirmation=False,
            )
        cross = _find_exact_match(name, out_domain)
        if cross is not None:
            return self._cross_domain_action(base, cross)
        near = _find_near_duplicate(name, in_domain)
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

    @staticmethod
    def _cross_domain_action(base: dict, page: WikiPageRef) -> ConceptEntityPlanAction:
        """Plan-only (§4.7): a same-name page exists in another domain. The
        human decides between a cross-domain See Also pair or a new page
        with a domain-suffixed slug; evidence is never merged across
        domains, so apply_safe_creates always skips this action."""
        return ConceptEntityPlanAction(
            **base,
            action="propose_cross_domain_link",
            target_slug=page.slug,
            reason=(
                f"candidate matches page '{page.slug}' in domain '{page.domain}'; evidence stays "
                "domain-scoped — review for a cross-domain See Also or a domain-suffixed new page"
            ),
            requires_confirmation=True,
        )

    def _propose_confidence_promotions(self, actions: list[ConceptEntityPlanAction]) -> list[ConceptEntityPlanAction]:
        """Plan-only recommendation (never applied by apply_safe_creates):
        once an update_concept/update_entity action would bring a low-
        confidence page's distinct supporting sources to two or more,
        append one propose_confidence_promotion action per target page so a
        human can review and promote low -> medium.
        """
        proposals: list[ConceptEntityPlanAction] = []
        proposed_slugs: set[str] = set()
        for action in actions:
            if action.action not in {"update_concept", "update_entity"} or not action.target_slug:
                continue
            if action.target_slug in proposed_slugs:
                continue
            target = self._resolve_page_path(action.kind, action.target_slug)
            if not target.exists():
                continue
            frontmatter, _ = _read_markdown(target)
            if str(frontmatter.get("confidence")) != "low":
                continue
            existing_sources = {
                str(entry.get("source_slug"))
                for entry in frontmatter.get("supporting_sources") or []
                if isinstance(entry, dict) and entry.get("source_slug")
            }
            resulting_count = len(existing_sources | {action.source_slug})
            if resulting_count < 2:
                continue
            proposed_slugs.add(action.target_slug)
            proposals.append(
                ConceptEntityPlanAction(
                    candidate_id=f"{action.candidate_id}:promote",
                    action="propose_confidence_promotion",
                    target_slug=action.target_slug,
                    reason=(
                        f"low-confidence page would have {resulting_count} distinct supporting sources "
                        "after this update; propose promoting confidence to medium"
                    ),
                    evidence=[],
                    requires_confirmation=True,
                    kind=action.kind,
                    candidate_name=action.candidate_name,
                    description=None,
                    source_slug=action.source_slug,
                    source_path=action.source_path,
                    source_title=action.source_title,
                    group=None,
                )
            )
        return proposals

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
        """All pages of a kind, flat or nested one level under a <domain>/
        subdirectory. Domain comes from frontmatter, falling back to the
        directory name; legacy flat pages have domain None."""
        directory = self.wiki / ("concepts" if kind == "concept" else "entities")
        pages: list[WikiPageRef] = []
        if not directory.exists():
            return pages
        for path in sorted(directory.rglob("*.md")):
            frontmatter, _ = _read_markdown(path)
            aliases = frontmatter.get("aliases") or []
            if not isinstance(aliases, list):
                aliases = [str(aliases)]
            domain = frontmatter.get("domain")
            if not isinstance(domain, str) or not domain:
                domain = path.parent.name if path.parent != directory else None
            pages.append(
                WikiPageRef(
                    slug=str(frontmatter.get("slug") or path.stem),
                    title=str(frontmatter.get("title") or path.stem),
                    aliases=[str(alias) for alias in aliases],
                    path=path,
                    domain=domain,
                )
            )
        return pages

    def _target_path(self, action: ConceptEntityPlanAction) -> Path:
        directory = self.wiki / ("concepts" if action.kind == "concept" else "entities")
        if action.domain:
            directory = directory / action.domain
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{action.target_slug}.md"

    def _resolve_page_path(self, kind: str, slug: str) -> Path:
        """Read-only path lookup for an existing concept/entity page. Unlike
        `_target_path`, this never creates the parent directory, so it is
        safe to call from plan-only and preview (dry-run) code paths.
        Searches the flat legacy location first, then domain subdirectories;
        slugs are unique across the whole library, so the first hit wins."""
        directory = self.wiki / ("concepts" if kind == "concept" else "entities")
        flat = directory / f"{slug}.md"
        if flat.exists() or not directory.exists() or not slug:
            return flat
        for path in sorted(directory.rglob(f"{slug}.md")):
            return path
        return flat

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

    def _update_index(self, *, kind: str, target_slug: str, title: str, description: str | None, domain: str | None = None) -> None:
        """Upsert one `## Key Concepts` / `## Key Entities` summary line.

        Format: `- [[slug|Title]] — <one-line summary> · <YYYY-MM-DD>`.
        Matched by the `- [[slug|` prefix anywhere in the file: an existing
        line has its summary kept as-is (backfilled from `description` only
        if it had none yet) and only the date refreshed; otherwise a new
        line is appended to the section — the plain legacy heading for
        undomained pages, `## Key Concepts · <domain>` for domained ones
        (§4.7 per-domain index sections). Both create and update flows call
        this.
        """
        index = self.wiki / "index.md"
        text = index.read_text(encoding="utf-8")
        today = datetime.now(timezone.utc).date().isoformat()
        line_pattern = re.compile(rf"^- \[\[{re.escape(target_slug)}\|[^\]]*\]\].*$", re.MULTILINE)
        match = line_pattern.search(text)
        if match:
            kept_summary = _existing_index_summary(match.group(0)) or _index_summary(description)
            new_line = f"- [[{target_slug}|{title}]] — {kept_summary} · {today}"
            text = text[: match.start()] + new_line + text[match.end() :]
            index.write_text(text, encoding="utf-8")
            return
        heading = "## Key Concepts" if kind == "concept" else "## Key Entities"
        if domain:
            heading = f"{heading} · {domain}"
        new_line = f"- [[{target_slug}|{title}]] — {_index_summary(description)} · {today}"
        text = _append_line_to_section(text, heading, new_line)
        index.write_text(text, encoding="utf-8")

    def _append_log(self, op: str, status: str, message: str) -> None:
        self._ensure_structure()
        log = self.wiki / "log.md"
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with log.open("a", encoding="utf-8") as handle:
            handle.write(f"\n{now} | {op} | system | {status} | {message}\n")


def _candidate_page(action: ConceptEntityPlanAction) -> str:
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
            **({"domain": action.domain} if action.domain else {}),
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
            **({"domain": action.domain} if action.domain else {}),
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
    body = f"""# {action.candidate_name}

## Definition

{description}

## Source Evidence

- Source: [[{action.source_slug}|{action.source_title or action.source_slug}]]
- Candidate: `{action.candidate_id}`
- Evidence anchors: {", ".join(action.evidence)}

## Review Notes

This page was created by the P2.1 safe-create workflow as a low-confidence draft. It must remain reviewable, source-grounded, and must not be promoted, merged, or renamed without an explicit plan and user confirmation.
"""
    return (
        "---\n"
        + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n"
        + body
    )


def _serialize_page(frontmatter: dict, body: str) -> str:
    return "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body


def _source_evidence_line(action: ConceptEntityPlanAction) -> str:
    title = action.source_title or action.source_slug
    evidence = ", ".join(action.evidence)
    return f"- Source: [[{action.source_slug}|{title}]] — candidate `{action.candidate_id}`, evidence: {evidence}"


def _has_recorded_supporting_source(supporting_sources: object, source_slug: str, candidate_id: str) -> bool:
    if not isinstance(supporting_sources, list):
        return False
    return any(
        isinstance(entry, dict)
        and str(entry.get("source_slug")) == source_slug
        and str(entry.get("candidate_id")) == candidate_id
        for entry in supporting_sources
    )


def _append_line_to_section(text: str, heading: str, line: str) -> str:
    """Append `line` to the end of the section under `heading` (e.g.
    '## Source Evidence' or '## Key Concepts'), creating the section at the
    end of the document if it does not exist yet. Always appends
    unconditionally; callers are responsible for idempotency checks."""
    idx = text.find(heading)
    if idx == -1:
        return text.rstrip("\n") + f"\n\n{heading}\n\n{line}\n"
    content_start = idx + len(heading)
    next_idx = text.find("\n## ", content_start)
    section_end = len(text) if next_idx == -1 else next_idx
    prefix = text[:section_end].rstrip("\n")
    rest = text[section_end:]
    has_content = text[content_start:section_end].strip() != ""
    separator = "\n" if has_content else "\n\n"
    return f"{prefix}{separator}{line}\n{rest}"


_SENTENCE_END_RE = re.compile("[。！？.!?]")
_INDEX_SUMMARY_SUFFIX_RE = re.compile(r"\]\]\s+—\s+(?P<summary>.*?)\s+·\s+\d{4}-\d{2}-\d{2}\s*$")


def _index_summary(description: str | None, limit: int = 60) -> str:
    """One-line index summary: first sentence of `description`, capped at
    `limit` characters. Falls back to '待审阅' when there is no description."""
    if not description:
        return "待审阅"
    normalized = re.sub(r"\s+", " ", str(description)).strip()
    if not normalized:
        return "待审阅"
    match = _SENTENCE_END_RE.search(normalized)
    first_sentence = normalized[: match.end()] if match else normalized
    return first_sentence[:limit]


def _existing_index_summary(line: str) -> str | None:
    match = _INDEX_SUMMARY_SUFFIX_RE.search(line)
    return match.group("summary") if match else None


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
