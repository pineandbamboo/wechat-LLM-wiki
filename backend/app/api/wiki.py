"""Read-mostly wiki browsing API plus the two safe candidate operations.

Write operations are limited to what AGENTS.md allows without human
confirmation: dry-run planning and low-confidence safe creates. Merge,
rename, dedup and confidence promotion stay plan-only by design.
"""

import re
from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.config import settings
from app.wiki.candidates import ConceptEntityPlanner

router = APIRouter(prefix="/wiki", tags=["wiki"])

PAGE_KINDS = {"sources", "concepts", "entities", "synthesis"}
META_PAGES = {"index": "index.md", "overview": "overview.md", "questions": "QUESTIONS.md", "log": "log.md"}
_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")

# Frontmatter keys exposed in list views (keep payloads small).
_LIST_KEYS = (
    "title",
    "slug",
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


@router.get("/pages")
def list_pages(kind: str = "sources") -> dict:
    if kind not in PAGE_KINDS:
        raise HTTPException(status_code=404, detail=f"Unknown wiki section: {kind}")
    directory = _wiki_root() / kind
    pages = []
    if directory.exists():
        for path in sorted(directory.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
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
        "skipped": [action.to_dict() for action in result.skipped_actions],
    }
