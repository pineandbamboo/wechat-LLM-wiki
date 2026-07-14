"""Wiki lint core (P-D3.5, docs/DIGEST_LAYER_REDESIGN.md).

Production experience says drift is the dominant failure mode ("lint is NOT
optional; we run it on a timer"), so this module is importable by the
ingest pipeline — `maybe_autolint` fires a full pass every N ingests — and
`scripts/wiki_lint.py` stays as the manual CLI wrapper.

Checks (the community-validated six, plus the original structural ones):
  frontmatter / stub / broken-wikilink / source-schema / raw-path (legacy)
  skill-schema     — DIGEST_SKILL.md structure (P-D3.2)
  page-schema      — required frontmatter fields per page type
  staleness        — concept/entity pages untouched for lint_stale_days
  coverage-gap     — names proposed as create_* by >= 2 sources with no page
  index-drift      — concept/entity pages missing from index.md
  orphan           — pages with no inbound wikilink outside index/log
  duplicate        — near-duplicate titles within the same kind AND domain
                     (cross-domain same names are by design, §4.7)

Deterministic metadata may be auto-fixed elsewhere; this module only
reports — semantic problems always go to a human.
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from app.core.config import settings
from app.digest.skill import SKILL_FILENAME, missing_skill_sections
from app.utils.slug import make_slug

logger = logging.getLogger(__name__)

RE_WIKILINK = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")

_REQUIRED_PAGE_FIELDS = {
    "concept": ("title", "slug", "confidence", "review_status"),
    "entity": ("title", "slug", "confidence", "review_status"),
}

_SYSTEM_FILES = {"index.md", "log.md", "overview.md", "QUESTIONS.md"}


def read_frontmatter(path: Path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, text
    try:
        return yaml.safe_load(parts[1]) or {}, parts[2]
    except Exception:
        return None, text


def is_template_path(path: Path, wiki: Path) -> bool:
    try:
        return "templates" in path.relative_to(wiki).parts
    except ValueError:
        return False


def wikilink_scan_body(fm: dict, body: str) -> str:
    if fm.get("type") != "source":
        return body
    start = body.find("\n## Extracted Content")
    if start == -1:
        return body
    next_section = body.find("\n## Transcript", start + 1)
    if next_section == -1:
        next_section = body.find("\n## Images / Assets", start + 1)
    if next_section == -1:
        next_section = body.find("\n## Concepts Extracted", start + 1)
    if next_section == -1:
        return body[:start]
    return body[:start] + body[next_section:]


def append_log(root: Path, status: str, message: str) -> None:
    log_path = root / "wiki" / "log.md"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        log_path.write_text("---\ntype: system-log\ngraph-excluded: true\n---\n# Log\n", encoding="utf-8")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with log_path.open("a", encoding="utf-8") as f:
        f.write(f"\n{now} | lint | system | {status} | {message}\n")


def _page_kind(path: Path, wiki: Path) -> str | None:
    try:
        parts = path.relative_to(wiki).parts
    except ValueError:
        return None
    return parts[0] if len(parts) > 1 or parts[0] not in _SYSTEM_FILES else None


def collect_issues(root: Path):
    wiki = root / "wiki"
    issues = []
    files = list(wiki.rglob("*.md")) if wiki.exists() else []
    slugs = {p.stem for p in files}
    stale_cutoff = datetime.now(timezone.utc).date() - timedelta(days=settings.lint_stale_days)

    index_text = ""
    index_path = wiki / "index.md"
    if index_path.exists():
        index_text = index_path.read_text(encoding="utf-8")

    inbound: set[str] = set()
    create_proposals: dict[str, set[str]] = defaultdict(set)  # slug -> source slugs
    pages_meta: list[tuple[Path, dict]] = []  # concept/entity pages

    for p in files:
        fm, body = read_frontmatter(p)
        if fm is None:
            issues.append(("frontmatter", p, "missing or invalid YAML frontmatter"))
            continue
        if "type" not in fm:
            issues.append(("frontmatter", p, "missing type"))
        if is_template_path(p, wiki):
            continue
        if len(body.strip()) < 100 and p.name not in {"log.md", "QUESTIONS.md"}:
            issues.append(("stub", p, "body shorter than 100 chars"))
        if p.name == SKILL_FILENAME:
            # P-D3.2: a broken skill edit silently shifts digest behavior
            # across the whole library — catch structural damage here.
            for heading in missing_skill_sections(body):
                issues.append(("skill-schema", p, f"missing required section '{heading}'"))
        if p.name not in _SYSTEM_FILES:
            for link in RE_WIKILINK.findall(wikilink_scan_body(fm, body)):
                if link not in slugs:
                    issues.append(("broken-wikilink", p, f"missing target [[{link}]]"))
                elif link != p.stem:
                    inbound.add(link)
        else:
            for link in RE_WIKILINK.findall(body):
                if link not in slugs:
                    issues.append(("broken-wikilink", p, f"missing target [[{link}]]"))

        page_type = str(fm.get("type") or "")
        if page_type == "source":
            for key in ["source_url", "raw_path", "raw_sha256", "platform", "collected_at"]:
                if not fm.get(key):
                    issues.append(("source-schema", p, f"missing {key}"))
            raw_path = fm.get("raw_path")
            if raw_path and not Path(raw_path).exists():
                # Allow relative to root.
                if not (root / raw_path).exists():
                    issues.append(("raw-path", p, f"raw_path not found: {raw_path}"))
            for candidate in fm.get("digest_candidates") or []:
                if not isinstance(candidate, dict):
                    continue
                if str(candidate.get("proposed_action") or "").startswith("create_"):
                    name = str(candidate.get("name") or "")
                    if name:
                        create_proposals[make_slug(name, fallback=name)].add(str(fm.get("slug") or p.stem))
        elif page_type in _REQUIRED_PAGE_FIELDS:
            for key in _REQUIRED_PAGE_FIELDS[page_type]:
                if not fm.get(key):
                    issues.append(("page-schema", p, f"missing {key}"))
            updated = fm.get("updated")
            try:
                updated_date = datetime.strptime(str(updated), "%Y-%m-%d").date() if updated else None
            except ValueError:
                updated_date = None
            if updated_date is not None and updated_date < stale_cutoff:
                issues.append(("staleness", p, f"not updated since {updated_date} (> {settings.lint_stale_days}d)"))
            pages_meta.append((p, fm))

    # coverage gaps: proposed by >= 2 sources, still no page
    for slug, sources in sorted(create_proposals.items()):
        if len(sources) >= 2 and slug not in slugs:
            issues.append(
                ("coverage-gap", wiki / "index.md", f"'{slug}' proposed as create by {len(sources)} sources but has no page")
            )

    # index drift / orphans / in-domain duplicates over concept+entity pages
    seen_pairs: set[frozenset[str]] = set()
    by_group: dict[tuple[str, str | None], list[tuple[Path, dict]]] = defaultdict(list)
    for p, fm in pages_meta:
        kind = _page_kind(p, wiki)
        slug = str(fm.get("slug") or p.stem)
        if index_text and f"[[{slug}|" not in index_text and f"[[{slug}]]" not in index_text:
            issues.append(("index-drift", p, f"page missing from index.md: [[{slug}]]"))
        if slug not in inbound:
            issues.append(("orphan", p, "no inbound wikilink from any non-system page"))
        domain = fm.get("domain")
        if not isinstance(domain, str) or not domain:
            parent = p.parent.name
            domain = parent if parent not in {"concepts", "entities"} else None
        by_group[(kind or "", domain)].append((p, fm))
    from app.wiki.candidates import WikiPageRef, _find_near_duplicate

    for (kind, domain), group in by_group.items():
        refs = [
            WikiPageRef(
                slug=str(fm.get("slug") or p.stem),
                title=str(fm.get("title") or p.stem),
                aliases=[str(a) for a in (fm.get("aliases") or []) if a] if isinstance(fm.get("aliases"), list) else [],
                path=p,
                domain=domain,
            )
            for p, fm in group
        ]
        for index, ref in enumerate(refs):
            near = _find_near_duplicate(ref.title, refs[:index] + refs[index + 1:])
            if near is None:
                continue
            key = frozenset((ref.slug, near.slug))
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            issues.append(("duplicate", ref.path, f"near-duplicate of [[{near.slug}]] in domain {domain or '(flat)'}"))

    return files, issues


def write_report(root: Path, files, issues) -> Path:
    outputs = root / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    by_kind = Counter(kind for kind, _, _ in issues)
    report = [
        "---",
        "type: lint-report",
        "graph-excluded: true",
        "---",
        "# Wiki Lint Report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        f"Files checked: {len(files)}",
        f"Issues: {len(issues)}" + (f" ({dict(by_kind)})" if issues else ""),
        "",
        "## Issues",
        "",
    ]
    if not issues:
        report.append("No issues found.")
    else:
        for kind, p, msg in issues:
            report.append(f"- **{kind}** `{p}`: {msg}")
    out = outputs / f"lint-{datetime.now().strftime('%Y-%m-%d')}.md"
    out.write_text("\n".join(report), encoding="utf-8")
    return out


def run_lint(root: Path) -> Path:
    files, issues = collect_issues(root)
    out = write_report(root, files, issues)
    append_log(root, "completed", f"output={out.as_posix()} issues={len(issues)}")
    return out


_LOG_OP_RE = re.compile(r"^.{19} \| (?P<op>[a-z_]+) \| ", re.MULTILINE)


def maybe_autolint(root: Path) -> Path | None:
    """P-D3.5: run lint automatically once every `lint_every_n_ingests`
    successful ingests (counted from wiki/log.md since the last lint entry).
    Never raises — a lint failure must not sink an ingest."""
    every = settings.lint_every_n_ingests
    if every <= 0:
        return None
    try:
        log_path = root / "wiki" / "log.md"
        if not log_path.exists():
            return None
        ops = _LOG_OP_RE.findall(log_path.read_text(encoding="utf-8"))
        since_last_lint = 0
        for op in reversed(ops):
            if op == "lint":
                break
            if op == "ingest":
                since_last_lint += 1
        if since_last_lint < every:
            return None
        return run_lint(root)
    except Exception:
        logger.exception("auto-lint failed for %s", root)
        return None
