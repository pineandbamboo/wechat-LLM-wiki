"""Read-mostly wiki browsing API plus the two safe candidate operations.

Write operations are limited to what AGENTS.md allows without human
confirmation: dry-run planning, and safe apply (low-confidence creates plus
deterministic updates to existing low-confidence pages: supporting_sources,
source_count, updated, Source Evidence). Merge, rename, dedup and confidence
promotion stay plan-only by design.
"""

import re
from datetime import datetime, timezone
from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.core.config import settings
from app.digest.merger import (
    MergeDrafter,
    build_merge_drafter,
    collect_new_evidence,
    append_contradictions,
    append_open_questions,
    contradiction_question,
    extract_definition,
    load_drafts,
    make_draft_record,
    merge_drafts_dir,
    replace_definition,
    save_draft,
)
from app.digest.registry import build_digest_provider
from app.digest.service import DigestService
from app.digest.skill import load_digest_skill
from app.wiki.candidates import ConceptEntityPlanner
from app.wiki.compiler import WikiCompiler
from app.wiki.domains import configured_domains

router = APIRouter(prefix="/wiki", tags=["wiki"])

PAGE_KINDS = {"sources", "concepts", "entities", "synthesis"}
META_PAGES = {"index": "index.md", "overview": "overview.md", "questions": "QUESTIONS.md", "log": "log.md"}
_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")

# Frontmatter keys exposed in list views (keep payloads small).
_LIST_KEYS = (
    "title",
    "slug",
    "domain",
    "platform",
    "media_type",
    "source_url",
    "collected_at",
    "confidence",
    "parsing_status",
    "digest_status",
    "sync_status",
    "review_status",
    "generated_by",
    "tags",
)


class CandidateRequest(BaseModel):
    source_slug: str


class MergeDraftResolveRequest(BaseModel):
    draft_id: str
    approve: bool


class DigestRerunRequest(BaseModel):
    source_slug: str
    force: bool = True


def _digest_service_for(request: Request) -> DigestService:
    factory = getattr(request.app.state, "digest_service_factory", None)
    return factory() if factory is not None else DigestService()


def _merge_drafter_for(request: Request) -> MergeDrafter | None:
    factory = getattr(request.app.state, "merge_drafter_factory", None)
    if factory is not None:
        return factory()
    return build_merge_drafter(build_digest_provider())


# Mirrors scripts/wiki_lint.py semantics.
_WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")


def _link_scan_body(frontmatter: dict, body: str) -> str:
    """Exclude the raw Extracted Content of source pages from link scanning,
    so literal [[...]] inside archived article text does not create edges."""
    if frontmatter.get("type") != "source":
        return body
    start = body.find("\n## Extracted Content")
    if start == -1:
        return body
    for heading in ("\n## Transcript", "\n## Images / Assets", "\n## Concepts Extracted"):
        next_section = body.find(heading, start + 1)
        if next_section != -1:
            return body[:start] + body[next_section:]
    return body[:start]


def _wiki_root() -> Path:
    return settings.knowledge_base_root / "wiki"


def _safe_page_path(kind: str, slug: str) -> Path:
    if kind not in PAGE_KINDS:
        raise HTTPException(status_code=404, detail=f"Unknown wiki section: {kind}")
    if not _SLUG_RE.match(slug) or ".." in slug:
        raise HTTPException(status_code=400, detail="Invalid slug")
    root = _wiki_root() / kind
    path = (root / f"{slug}.md").resolve()
    if not path.is_relative_to(root.resolve()):
        raise HTTPException(status_code=400, detail="Invalid slug")
    if not path.exists() and root.exists():
        # domain layer (§4.7): concepts/entities/synthesis may live one
        # level down in a <domain>/ subdirectory; slugs stay unique
        for candidate in sorted(root.rglob(f"{slug}.md")):
            resolved = candidate.resolve()
            if resolved.is_relative_to(root.resolve()):
                return resolved
    if not path.exists():
        raise HTTPException(status_code=404, detail="Page not found")
    return path


def _read_page(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}, text
    try:
        _, fm_text, body = text.split("---", 2)
        return yaml.safe_load(fm_text) or {}, body.lstrip("\n")
    except (ValueError, yaml.YAMLError):
        return {}, text


@router.get("/domains")
def list_domains() -> dict:
    """Controlled domain vocabulary (§4.7) for the console's submission
    dropdown. The inbox fallback is always last."""
    return {
        "domains": [
            {"name": domain.name, "description": domain.description}
            for domain in configured_domains()
        ]
    }


@router.get("/pages")
def list_pages(kind: str = "sources") -> dict:
    if kind not in PAGE_KINDS:
        raise HTTPException(status_code=404, detail=f"Unknown wiki section: {kind}")
    directory = _wiki_root() / kind
    pages = []
    if directory.exists():
        for path in sorted(directory.rglob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
            frontmatter, _ = _read_page(path)
            summary = {key: frontmatter.get(key) for key in _LIST_KEYS if frontmatter.get(key) is not None}
            summary["slug"] = str(frontmatter.get("slug") or path.stem)
            summary["title"] = str(frontmatter.get("title") or path.stem)
            summary["candidate_count"] = len(frontmatter.get("digest_candidates") or [])
            pages.append(summary)
    return {"kind": kind, "pages": pages}


@router.get("/pages/{kind}/{slug}")
def get_page(kind: str, slug: str) -> dict:
    path = _safe_page_path(kind, slug)
    frontmatter, body = _read_page(path)
    return {
        "kind": kind,
        "slug": slug,
        "title": str(frontmatter.get("title") or slug),
        "frontmatter": frontmatter,
        "body": body,
    }


@router.get("/meta/{name}")
def get_meta_page(name: str) -> dict:
    filename = META_PAGES.get(name.lower())
    if filename is None:
        raise HTTPException(status_code=404, detail=f"Unknown meta page: {name}")
    path = _wiki_root() / filename
    if not path.exists():
        return {"name": name, "body": "", "missing": True}
    frontmatter, body = _read_page(path)
    return {"name": name, "frontmatter": frontmatter, "body": body, "missing": False}


@router.get("/graph")
def get_graph(include_system: bool = False) -> dict:
    """Aggregate wiki pages into a link graph.

    Nodes are pages under sources/concepts/entities/synthesis; edges come
    from body wikilinks, frontmatter supporting_sources, and digest
    candidate matched_slug values. Unresolved targets become ghost nodes,
    matching Obsidian's unresolved-link behaviour.
    """
    wiki_root = _wiki_root()
    nodes: dict[str, dict] = {}
    slug_to_id: dict[str, str] = {}
    page_links: list[tuple[str, str]] = []  # (source node id, target slug)
    # source node id -> list of chapters [{title, concept slugs}] from
    # digest_outline; rendered as intermediate hierarchy nodes.
    outlines: dict[str, list[dict]] = {}

    for kind in ("sources", "concepts", "entities", "synthesis"):
        directory = wiki_root / kind
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*.md")):
            frontmatter, body = _read_page(path)
            if frontmatter.get("graph-excluded") is True and not include_system:
                continue
            slug = str(frontmatter.get("slug") or path.stem)
            node_id = f"{kind}/{slug}"
            nodes[node_id] = {
                "id": node_id,
                "kind": kind,
                "slug": slug,
                "title": str(frontmatter.get("title") or slug),
                "confidence": frontmatter.get("confidence"),
                "review_status": frontmatter.get("review_status"),
                "digest_status": frontmatter.get("digest_status"),
                "ghost": False,
            }
            slug_to_id.setdefault(slug, node_id)
            slug_to_id.setdefault(path.stem, node_id)

            chapters = _parse_outline(frontmatter)
            if chapters:
                outlines[node_id] = chapters

            targets: set[str] = set()
            for match in _WIKILINK_RE.findall(_link_scan_body(frontmatter, body)):
                target = match.strip().split("#", 1)[0].strip()
                if target and target != slug:
                    targets.add(target)
            for support in frontmatter.get("supporting_sources") or []:
                if isinstance(support, dict) and support.get("source_slug"):
                    targets.add(str(support["source_slug"]))
            for candidate in frontmatter.get("digest_candidates") or []:
                if isinstance(candidate, dict) and candidate.get("matched_slug"):
                    targets.add(str(candidate["matched_slug"]))
            page_links.extend((node_id, target) for target in targets)

    edges: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def _ghost_id(target_slug: str) -> str:
        target_id = f"ghost/{target_slug}"
        nodes.setdefault(
            target_id,
            {
                "id": target_id,
                "kind": "ghost",
                "slug": target_slug,
                "title": target_slug,
                "confidence": None,
                "review_status": None,
                "digest_status": None,
                "ghost": True,
            },
        )
        return target_id

    def _add_edge(source_id: str, target_id: str) -> None:
        key = (source_id, target_id)
        if key in seen or source_id == target_id:
            return
        seen.add(key)
        edges.append({"source": source_id, "target": target_id})

    # Hierarchy first: source -> chapter -> concept. Concepts covered by a
    # chapter hang off the chapter node, not directly off the source, so a
    # book renders as a tree instead of a flat star.
    outline_covered: dict[str, set[str]] = {}
    for source_id, chapters in outlines.items():
        covered: set[str] = set()
        source_slug = nodes[source_id]["slug"]
        for index, chapter in enumerate(chapters, start=1):
            chapter_id = f"chapter/{source_slug}/{index}"
            nodes[chapter_id] = {
                "id": chapter_id,
                "kind": "chapter",
                "slug": f"{source_slug}#chapter-{index}",
                "title": chapter["title"],
                "confidence": None,
                "review_status": None,
                "digest_status": None,
                "ghost": False,
                "parent": source_id,
            }
            _add_edge(source_id, chapter_id)
            for concept_slug in chapter["concepts"]:
                covered.add(concept_slug)
                target_id = slug_to_id.get(concept_slug) or _ghost_id(concept_slug)
                _add_edge(chapter_id, target_id)
        outline_covered[source_id] = covered

    for source_id, target_slug in page_links:
        if target_slug in outline_covered.get(source_id, set()):
            continue  # already reachable through its chapter
        target_id = slug_to_id.get(target_slug) or _ghost_id(target_slug)
        _add_edge(source_id, target_id)

    return {"nodes": list(nodes.values()), "edges": edges}


def _parse_outline(frontmatter: dict) -> list[dict]:
    chapters: list[dict] = []
    for chapter in frontmatter.get("digest_outline") or []:
        if not isinstance(chapter, dict) or not str(chapter.get("title") or "").strip():
            continue
        concepts: list[str] = []
        for concept in chapter.get("concepts") or []:
            if isinstance(concept, dict) and concept.get("slug"):
                concepts.append(str(concept["slug"]))
            elif isinstance(concept, str) and concept.strip():
                concepts.append(concept.strip())
        chapters.append({"title": str(chapter["title"]).strip(), "concepts": concepts})
    return chapters


@router.post("/digest/rerun")
async def rerun_digest(payload: DigestRerunRequest, request: Request) -> dict:
    """Re-run the LLM digest for one source page (default force=True).

    Useful for pages compiled before digest was configured, or after
    switching models. Note: enabled sync sinks are not re-published here;
    the next ingest or a manual sync handles that."""
    source_path = _safe_page_path("sources", payload.source_slug)
    service = _digest_service_for(request)
    result = await service.digest_source_page(source_path, force=payload.force)
    compiler = WikiCompiler(root=settings.knowledge_base_root)
    compiler.append_log(
        "digest",
        payload.source_slug,
        result.status,
        f"manual rerun source={source_path.as_posix()} model={result.model or 'null'} warnings={len(result.warnings)}",
    )
    return {
        "status": result.status,
        "source_slug": payload.source_slug,
        "model": result.model,
        "warnings": result.warnings,
    }


@router.post("/digest/rerun-missing")
async def rerun_missing_digests(request: Request) -> dict:
    """Re-run digest for every source page whose digest never succeeded
    (missing/pending/skipped status). Runs sequentially; with a live model
    this can take a while for large wikis."""
    directory = _wiki_root() / "sources"
    service = _digest_service_for(request)
    compiler = WikiCompiler(root=settings.knowledge_base_root)
    results = []
    if directory.exists():
        for path in sorted(directory.glob("*.md")):
            frontmatter, _ = _read_page(path)
            if frontmatter.get("digest_status") in {"success", "warning", "unchanged"}:
                continue
            slug = str(frontmatter.get("slug") or path.stem)
            try:
                result = await service.digest_source_page(path, force=True)
                results.append({"source_slug": slug, "status": result.status, "warnings": result.warnings})
                compiler.append_log(
                    "digest",
                    slug,
                    result.status,
                    f"batch rerun source={path.as_posix()} model={result.model or 'null'}",
                )
            except Exception as exc:  # keep batch going; report per page
                results.append({"source_slug": slug, "status": "error", "warnings": [str(exc)]})
    return {"processed": len(results), "results": results}


@router.post("/merge-drafts/generate")
async def generate_merge_drafts(payload: CandidateRequest, request: Request) -> dict:
    """P-D3.3 (§4.3): for each update-matched candidate of one source,
    produce a fused-definition draft as a reviewable diff. Never writes
    wiki pages — drafts land in the outputs/merge-drafts queue. Capped by
    DIGEST_MAX_MERGE_DRAFTS per request (cost ceiling)."""
    source_path = _safe_page_path("sources", payload.source_slug)
    drafter = _merge_drafter_for(request)
    if drafter is None or not drafter.configured():
        raise HTTPException(status_code=503, detail="merge drafts need a configured LLM provider")
    root = settings.knowledge_base_root
    wiki_root = _wiki_root()
    planner = ConceptEntityPlanner(root=root)
    plan = planner.plan_source(source_path)
    skill = load_digest_skill(wiki_root)
    pending_ids = {draft["id"] for draft in load_drafts(root, status="pending")}
    generated, skipped = [], []
    for action in plan.actions:
        if action.action not in {"update_concept", "update_entity"} or not action.target_slug:
            continue
        if len(generated) >= settings.digest_max_merge_drafts:
            skipped.append({"target_slug": action.target_slug, "reason": "cap reached"})
            continue
        draft_id = f"{action.target_slug}--{plan.source_slug}"
        if draft_id in pending_ids:
            skipped.append({"target_slug": action.target_slug, "reason": "pending draft exists"})
            continue
        target = planner._resolve_page_path(action.kind, action.target_slug)
        if not target.exists():
            continue
        _, target_body = _read_page(target)
        evidence = collect_new_evidence(
            wiki_root,
            [{"source_slug": plan.source_slug, "evidence": action.evidence}],
            only_source_slug=plan.source_slug,
        )
        if not evidence:
            skipped.append({"target_slug": action.target_slug, "reason": "no resolvable evidence"})
            continue
        old_definition = extract_definition(target_body)
        output = await drafter.draft(
            title=action.candidate_name,
            definition=old_definition,
            new_evidence=evidence,
            skill_text=skill.text if skill else None,
        )
        if output is None:
            skipped.append({"target_slug": action.target_slug, "reason": "draft call failed after retries"})
            continue
        record = make_draft_record(
            target_slug=action.target_slug,
            kind=action.kind,
            source_slug=plan.source_slug,
            old_definition=old_definition,
            output=output,
            model=drafter.model,
            evidence=evidence,
        )
        save_draft(root, record)
        generated.append(record)
    WikiCompiler(root=root).append_log(
        "merge_draft",
        payload.source_slug,
        "generated",
        f"drafts={len(generated)} skipped={len(skipped)} queue={merge_drafts_dir(root).as_posix()}",
    )
    return {"status": "generated", "drafts": generated, "skipped": skipped}


@router.get("/merge-drafts")
def list_merge_drafts(status: str = "pending") -> dict:
    drafts = load_drafts(settings.knowledge_base_root, status=None if status == "all" else status)
    return {"drafts": drafts}


@router.post("/merge-drafts/resolve")
def resolve_merge_draft(payload: MergeDraftResolveRequest) -> dict:
    """Human write gate: approval rewrites the page's Definition, appends
    Contradictions, and turns each contradiction into a QUESTIONS.md open
    question (§4.6). Rejection only marks the draft."""
    if not _SLUG_RE.match(payload.draft_id) or ".." in payload.draft_id:
        raise HTTPException(status_code=400, detail="Invalid draft id")
    root = settings.knowledge_base_root
    draft_path = merge_drafts_dir(root) / f"{payload.draft_id}.json"
    if not draft_path.exists():
        raise HTTPException(status_code=404, detail="Draft not found")
    import json as _json

    draft = _json.loads(draft_path.read_text(encoding="utf-8"))
    if draft.get("status") != "pending":
        raise HTTPException(status_code=409, detail=f"Draft already {draft.get('status')}")
    if not payload.approve:
        draft["status"] = "rejected"
        save_draft(root, draft)
        WikiCompiler(root=root).append_log("merge_draft", draft["target_slug"], "rejected", f"draft={draft['id']}")
        return {"status": "rejected", "draft": draft}
    planner = ConceptEntityPlanner(root=root)
    target = planner._resolve_page_path(draft["kind"], draft["target_slug"])
    if not target.exists():
        raise HTTPException(status_code=404, detail="Target page no longer exists")
    frontmatter, body = _read_page(target)
    body = replace_definition(body, draft["new_definition"])
    body = append_contradictions(body, draft.get("contradictions") or [])
    frontmatter["updated"] = datetime.now(timezone.utc).date().isoformat()
    target.write_text(
        "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body,
        encoding="utf-8",
    )
    title = str(frontmatter.get("title") or draft["target_slug"])
    questions_added = append_open_questions(
        _wiki_root(),
        [contradiction_question(title, item) for item in draft.get("contradictions") or []],
    )
    draft["status"] = "applied"
    save_draft(root, draft)
    WikiCompiler(root=root).append_log(
        "merge_draft",
        draft["target_slug"],
        "applied",
        f"draft={draft['id']} contradictions={len(draft.get('contradictions') or [])} questions_added={questions_added}",
    )
    return {"status": "applied", "draft": draft, "questions_added": questions_added}


@router.post("/candidates/plan")
def plan_candidates(payload: CandidateRequest) -> dict:
    source_path = _safe_page_path("sources", payload.source_slug)
    planner = ConceptEntityPlanner(root=settings.knowledge_base_root)
    plan = planner.plan_source(source_path)
    output = planner.save_plan(plan)
    return {"status": "planned", "output": output.as_posix(), "plan": plan.to_dict()}


@router.post("/candidates/apply-safe-creates")
def apply_safe_creates(payload: CandidateRequest) -> dict:
    source_path = _safe_page_path("sources", payload.source_slug)
    planner = ConceptEntityPlanner(root=settings.knowledge_base_root)
    plan = planner.plan_source(source_path)
    planner.save_plan(plan)
    result = planner.apply_safe_creates(plan)
    return {
        "status": "applied",
        "plan": plan.to_dict(),
        "created": [path.as_posix() for path in result.created_paths],
        "updated": [path.as_posix() for path in result.updated_paths],
        "skipped": [action.to_dict() for action in result.skipped_actions],
    }
