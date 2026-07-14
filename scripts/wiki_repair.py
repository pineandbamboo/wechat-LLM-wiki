#!/usr/bin/env python3
"""P-D3.0/P-D3.1 存量回灌与归域。

默认模式（P-D3.0）：对已落盘的 source 页重放 update_* 候选动作。
历史上 `apply_safe_creates` 只处理 create_concept/create_entity，
update_concept/update_entity 全部被跳过，导致已建好的 concept/entity 页
永远停留在 source_count=1。本脚本遍历 `<root>/wiki/sources/*.md`，对每个
source 重新调用 `ConceptEntityPlanner.plan_source()`（实时匹配当前 wiki
状态，不信任 frontmatter 里 digest 当时写死的 `matched_slug`——很多目标页
在 digest 时还不存在），只应用其中的 update_concept/update_entity 动作
（复用 candidates.py 的 `apply_safe_creates`，create/merge/promotion 等
动作原样跳过、不触碰）。

P-D3.1 扩展：
  --assign-domains  存量一次性归域（§4.7）。source 页走 LLM 封闭集分类；
                    concept/entity/synthesis 页优先按 supporting_sources
                    传播，其余直接分类；低置信一律归 inbox。页面文件迁入
                    `<kind>/<domain>/` 子目录、frontmatter 写入 `domain:`、
                    index 概念/实体行重归到按域分节，并把人工过目清单写到
                    `<root>/outputs/domain-assignment-<date>.md`。
  --relink          对存量 source 重跑 Stage B 语义链接（§4.2），刷新
                    digest_candidates 的 matched_slug/proposed_action 与
                    frontmatter `digest_link`；调用失败的 source 保持原样
                    （降级 = 现状字符串匹配）。

Usage:
    python scripts/wiki_repair.py                  # apply update replay
    python scripts/wiki_repair.py --dry-run        # preview only, writes nothing
    python scripts/wiki_repair.py --assign-domains [--dry-run]
    python scripts/wiki_repair.py --relink [--dry-run]
    python scripts/wiki_repair.py --root ./kb
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for path in (ROOT, BACKEND):
    if path.as_posix() not in sys.path:
        sys.path.insert(0, path.as_posix())

# Scripts run from the repo root, where pydantic-settings' relative
# env_file=".env" never finds backend/.env; load it explicitly before the
# app settings object is instantiated so LLM credentials resolve. Guarded
# to CLI execution: importing this module (e.g. from tests) must not
# mutate os.environ for the whole process.
from dotenv import load_dotenv  # noqa: E402

if __name__ == "__main__":
    load_dotenv(BACKEND / ".env")

import yaml  # noqa: E402

from app.digest.linker import (  # noqa: E402
    SemanticLinker,
    apply_alignments,
    build_semantic_linker,
    cross_domain_hits,
    link_meta_frontmatter,
    load_namespace,
    mentions_from_candidates,
    shortlist,
)
from app.digest.models import StructuredDigestCandidate  # noqa: E402
from app.digest.registry import build_digest_provider  # noqa: E402
from app.digest.skill import load_digest_skill  # noqa: E402
from app.wiki.candidates import ConceptEntityPlanAction, ConceptEntityPlanner  # noqa: E402
from app.wiki.compiler import WikiCompiler  # noqa: E402
from app.wiki.domains import INBOX_DOMAIN, configured_domains, is_valid_domain  # noqa: E402

UPDATE_ACTIONS = {"update_concept", "update_entity"}


def _repair_source(planner: ConceptEntityPlanner, source_path: Path, *, dry_run: bool) -> dict:
    """Plan one source page and apply only its update_* actions.

    Every update_* action is previewed first (read-only) so the report can
    tell "target page missing" apart from "candidate already recorded"
    (idempotent no-op). In real (non-dry-run) mode, only the actions the
    preview says would change something are handed to the shared
    `apply_safe_creates` function, so create/merge/promotion actions in the
    same plan are never touched by this script.
    """
    plan = planner.plan_source(source_path)
    update_actions = [action for action in plan.actions if action.action in UPDATE_ACTIONS]
    other_actions = [action for action in plan.actions if action.action not in UPDATE_ACTIONS]
    non_update_action_counts: Counter[str] = Counter(action.action for action in other_actions)

    skip_reason_counts: Counter[str] = Counter()
    would_update: list[ConceptEntityPlanAction] = []
    preview_paths: dict[str, Path] = {}
    for action in update_actions:
        target, would_change = planner.preview_update(action)
        preview_paths[action.candidate_id] = target
        if not target.exists():
            skip_reason_counts["target_missing"] += 1
        elif not would_change:
            skip_reason_counts["already_applied"] += 1
        else:
            would_update.append(action)

    if dry_run:
        for action in would_update:
            target = preview_paths[action.candidate_id]
            print(f"would update: {target.as_posix()} (candidate={action.candidate_id}, source={plan.source_slug})")
        applied_paths = [preview_paths[action.candidate_id] for action in would_update]
    elif would_update:
        filtered_plan = replace(plan, actions=would_update)
        result = planner.apply_safe_creates(filtered_plan)
        applied_paths = list(result.updated_paths)
        if result.skipped_actions:
            # Defensive: preview and apply should always agree in this
            # single-process, sequential script; count divergence if it
            # ever happens instead of silently dropping it.
            skip_reason_counts["apply_skipped_after_preview"] += len(result.skipped_actions)
    else:
        applied_paths = []

    return {
        "source_slug": plan.source_slug,
        "update_candidates": len(update_actions),
        "applied": len(applied_paths),
        "applied_paths": [path.as_posix() for path in applied_paths],
        "skip_reasons": dict(skip_reason_counts),
        "non_update_actions": dict(non_update_action_counts),
    }


def run_repair(root: Path, *, dry_run: bool = False) -> dict:
    sources_dir = root / "wiki" / "sources"
    if not sources_dir.exists():
        raise SystemExit(f"sources directory not found: {sources_dir}")

    planner = ConceptEntityPlanner(root=root)
    reports = [
        _repair_source(planner, source_path, dry_run=dry_run) for source_path in sorted(sources_dir.glob("*.md"))
    ]

    total_applied = sum(report["applied"] for report in reports)
    total_skipped = sum(sum(report["skip_reasons"].values()) for report in reports)
    non_update_totals: Counter[str] = Counter()
    skip_reason_totals: Counter[str] = Counter()
    for report in reports:
        non_update_totals.update(report["non_update_actions"])
        skip_reason_totals.update(report["skip_reasons"])

    summary = {
        "root": root.as_posix(),
        "dry_run": dry_run,
        "sources_scanned": len(reports),
        "updates_applied": total_applied,
        "updates_skipped": total_skipped,
        "skip_reasons_by_type": dict(skip_reason_totals),
        "non_update_actions_by_type": dict(non_update_totals),
        "reports": reports,
    }

    if not dry_run and total_applied:
        compiler = WikiCompiler(root=root)
        compiler.append_log(
            "repair",
            "wiki_repair",
            "completed",
            f"sources={len(reports)} updated={total_applied} skipped={total_skipped}",
        )

    return summary


# --------------------------------------------------------------------------
# P-D3.1: shared markdown helpers for the domain / relink modes
# --------------------------------------------------------------------------


def _read_markdown(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) != 3:
        return {}, text
    return yaml.safe_load(parts[1]) or {}, parts[2]


def _write_markdown(path: Path, frontmatter: dict, body: str) -> None:
    path.write_text(
        "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---" + body,
        encoding="utf-8",
    )


def _first_sentence(body: str, heading: str, limit: int = 160) -> str:
    idx = body.find(heading)
    if idx == -1:
        return ""
    section = body[idx + len(heading):]
    next_heading = section.find("\n## ")
    if next_heading != -1:
        section = section[:next_heading]
    text = re.sub(r"\s+", " ", section).strip()
    match = re.search("[。！？.!?]", text)
    return (text[: match.end()] if match else text)[:limit]


def _build_live_linker() -> SemanticLinker:
    linker = build_semantic_linker(build_digest_provider())
    if linker is None:
        raise SystemExit(
            "no configured LLM provider: set MODEL_API_KEY in backend/.env "
            "(this mode needs the closed-set model call)"
        )
    return linker


def _existing_domain(frontmatter: dict, path: Path, kind_dir: Path) -> str | None:
    domain = frontmatter.get("domain")
    if isinstance(domain, str) and is_valid_domain(domain):
        return domain
    if path.parent != kind_dir and is_valid_domain(path.parent.name):
        return path.parent.name
    return None


# --------------------------------------------------------------------------
# P-D3.1: --relink (Stage B replay over existing sources)
# --------------------------------------------------------------------------


def run_relink(root: Path, *, dry_run: bool = False, linker: SemanticLinker | None = None) -> dict:
    sources_dir = root / "wiki" / "sources"
    if not sources_dir.exists():
        raise SystemExit(f"sources directory not found: {sources_dir}")
    linker = linker or _build_live_linker()
    wiki_root = root / "wiki"
    skill = load_digest_skill(wiki_root)
    domains_active = len(configured_domains()) > 1
    reports: list[dict] = []
    for source_path in sorted(sources_dir.glob("*.md")):
        frontmatter, body = _read_markdown(source_path)
        raw_candidates = frontmatter.get("digest_candidates") or []
        if not raw_candidates or frontmatter.get("source_type") == "personal-writing":
            continue
        try:
            structured = [StructuredDigestCandidate.model_validate(c) for c in raw_candidates if isinstance(c, dict)]
        except Exception as exc:
            reports.append({"source": source_path.stem, "status": "invalid_candidates", "error": str(exc)})
            continue
        namespace = load_namespace(wiki_root)
        domain = frontmatter.get("domain")
        domain = domain if isinstance(domain, str) and domain else None
        mention_names = [c.name for c in structured]
        # inbox = "not yet routed": match against the whole library
        if domain and domain != INBOX_DOMAIN:
            in_domain = [p for p in namespace if p.domain in (None, domain)]
            cross = cross_domain_hits(mention_names, [p for p in namespace if p.domain not in (None, domain)])
        else:
            in_domain, cross = namespace, []
        classify = domain is None and domains_active
        result = asyncio.run(
            linker.link(
                mentions_from_candidates(structured),
                shortlist(mention_names, in_domain),
                cross_domain=cross,
                classify_domain=classify,
                skill_text=skill.text if skill else None,
            )
        )
        if result is None:
            reports.append({"source": source_path.stem, "status": "link_failed_kept_string_matching"})
            continue
        refined, meta = apply_alignments(structured, result)
        decisions = Counter(entry["decision"] for entry in meta.values())
        changed = sum(
            1
            for before, after in zip(structured, refined)
            if (before.matched_slug, before.proposed_action) != (after.matched_slug, after.proposed_action)
        )
        new_domain = None
        if classify:
            new_domain = result.source_domain or INBOX_DOMAIN
        report = {
            "source": source_path.stem,
            "status": "relinked",
            "decisions": dict(decisions),
            "candidates_changed": changed,
            "domain": domain or new_domain,
            "warnings": result.warnings,
        }
        reports.append(report)
        if dry_run:
            continue
        frontmatter["digest_candidates"] = [c.model_dump(mode="json") for c in refined]
        frontmatter["digest_link"] = link_meta_frontmatter(linker.model, meta)
        if new_domain and not frontmatter.get("domain"):
            frontmatter["domain"] = new_domain
        _write_markdown(source_path, frontmatter, body)
    summary = {
        "mode": "relink",
        "root": root.as_posix(),
        "dry_run": dry_run,
        "sources_relinked": sum(1 for r in reports if r["status"] == "relinked"),
        "sources_failed": sum(1 for r in reports if r["status"] != "relinked"),
        "candidates_changed": sum(r.get("candidates_changed", 0) for r in reports),
        "reports": reports,
    }
    if not dry_run and summary["sources_relinked"]:
        WikiCompiler(root=root).append_log(
            "relink",
            "wiki_repair",
            "completed",
            f"sources={summary['sources_relinked']} candidates_changed={summary['candidates_changed']}",
        )
    return summary


# --------------------------------------------------------------------------
# P-D3.1: --assign-domains (one-time backfill, §4.7)
# --------------------------------------------------------------------------


def run_assign_domains(
    root: Path,
    *,
    dry_run: bool = False,
    linker: SemanticLinker | None = None,
) -> dict:
    """Backfill domains for the existing library.

    Sources are classified by the model against the closed domain list.
    Concept/entity/synthesis pages first inherit the (unique) domain of
    their supporting sources — deterministic and cheap — and only the
    remainder goes to the model; anything low-confidence lands in inbox.
    Pages are then moved into `<kind>/<domain>/` and a human-review report
    is written to `<root>/outputs/`. The Raw layer is never touched.
    """
    wiki = root / "wiki"
    sources_dir = wiki / "sources"
    if not sources_dir.exists():
        raise SystemExit(f"sources directory not found: {sources_dir}")
    if len(configured_domains()) <= 1:
        raise SystemExit("domain layer disabled: WIKI_DOMAINS is empty")

    def classify(items: list[dict]) -> dict[str, tuple[str, str]]:
        if not items:
            return {}
        nonlocal linker
        linker = linker or _build_live_linker()
        results = asyncio.run(linker.classify_domains(items))
        # anything the model failed to answer stays unassigned -> inbox
        return {item["id"]: results.get(item["id"], (INBOX_DOMAIN, "low")) for item in items}

    # ---- 1. sources -------------------------------------------------------
    source_rows: list[dict] = []
    source_domains: dict[str, str] = {}
    to_classify: list[dict] = []
    source_pages: dict[str, tuple[Path, dict, str]] = {}
    for path in sorted(sources_dir.glob("*.md")):
        frontmatter, body = _read_markdown(path)
        slug = str(frontmatter.get("slug") or path.stem)
        source_pages[slug] = (path, frontmatter, body)
        existing = frontmatter.get("domain")
        if isinstance(existing, str) and is_valid_domain(existing):
            source_domains[slug] = existing
            source_rows.append({"slug": slug, "domain": existing, "confidence": "-", "method": "already-set"})
            continue
        to_classify.append(
            {
                "id": slug,
                "title": str(frontmatter.get("title") or slug),
                "description": _first_sentence(body, "## Summary"),
            }
        )
    for slug, (domain, confidence) in classify(to_classify).items():
        if confidence != "high":
            domain = INBOX_DOMAIN
        source_domains[slug] = domain
        source_rows.append({"slug": slug, "domain": domain, "confidence": confidence, "method": "llm"})

    # ---- 2. concept/entity/synthesis pages -------------------------------
    page_rows: list[dict] = []
    moves: list[tuple[Path, Path, dict, str]] = []  # (from, to, frontmatter, body)
    pending_pages: list[tuple[str, Path, dict, str, str]] = []  # kind, path, fm, body, slug
    to_classify = []
    for kind in ("concepts", "entities", "synthesis"):
        kind_dir = wiki / kind
        if not kind_dir.exists():
            continue
        for path in sorted(kind_dir.rglob("*.md")):
            frontmatter, body = _read_markdown(path)
            slug = str(frontmatter.get("slug") or path.stem)
            existing = _existing_domain(frontmatter, path, kind_dir)
            if existing:
                page_rows.append({"slug": slug, "kind": kind, "domain": existing, "method": "already-set"})
                if frontmatter.get("domain") != existing and not dry_run:
                    frontmatter["domain"] = existing
                    _write_markdown(path, frontmatter, body)
                continue
            supporting = {
                source_domains.get(str(entry.get("source_slug")))
                for entry in frontmatter.get("supporting_sources") or []
                if isinstance(entry, dict) and entry.get("source_slug")
            }
            supporting.discard(None)
            supporting.discard(INBOX_DOMAIN)
            if len(supporting) == 1:
                domain = next(iter(supporting))
                page_rows.append({"slug": slug, "kind": kind, "domain": domain, "method": "propagated"})
                moves.append((path, wiki / kind / domain / f"{slug}.md", {**frontmatter, "domain": domain}, body))
            else:
                pending_pages.append((kind, path, frontmatter, body, slug))
                to_classify.append(
                    {
                        "id": slug,
                        "title": str(frontmatter.get("title") or slug),
                        "description": _first_sentence(body, "## Definition") or _first_sentence(body, "## Summary"),
                    }
                )
    classified = classify(to_classify)
    for kind, path, frontmatter, body, slug in pending_pages:
        domain, confidence = classified.get(slug, (INBOX_DOMAIN, "low"))
        if confidence != "high":
            domain = INBOX_DOMAIN
        page_rows.append({"slug": slug, "kind": kind, "domain": domain, "method": f"llm:{confidence}"})
        moves.append((path, wiki / kind / domain / f"{slug}.md", {**frontmatter, "domain": domain}, body))

    # ---- 3. apply ---------------------------------------------------------
    planner = ConceptEntityPlanner(root=root)
    if not dry_run:
        for slug, row in ((r["slug"], r) for r in source_rows):
            if row["method"] != "llm":
                continue
            path, frontmatter, body = source_pages[slug]
            frontmatter["domain"] = row["domain"]
            _write_markdown(path, frontmatter, body)
        index_path = wiki / "index.md"
        index_text = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
        for src, dst, frontmatter, body in moves:
            dst.parent.mkdir(parents=True, exist_ok=True)
            _write_markdown(src, frontmatter, body)
            if src != dst:
                src.rename(dst)
        # regroup index concept/entity lines into per-domain sections
        if index_path.exists():
            for row in page_rows:
                if row["kind"] == "synthesis":
                    continue
                pattern = re.compile(rf"^- \[\[{re.escape(row['slug'])}\|(?P<title>[^\]]*)\]\](?P<rest>.*)$\n?", re.MULTILINE)
                match = pattern.search(index_text)
                title, summary = row["slug"], None
                if match:
                    title = match.group("title") or row["slug"]
                    summary_match = re.search(r"—\s+(?P<summary>.*?)\s+·\s+\d{4}-\d{2}-\d{2}\s*$", match.group(0))
                    summary = summary_match.group("summary") if summary_match else None
                    index_text = pattern.sub("", index_text, count=1)
                row["_title"], row["_summary"] = title, summary
            index_path.write_text(index_text, encoding="utf-8")
            for row in page_rows:
                if row["kind"] == "synthesis":
                    continue
                planner._update_index(
                    kind="concept" if row["kind"] == "concepts" else "entity",
                    target_slug=row["slug"],
                    title=row.get("_title") or row["slug"],
                    description=row.get("_summary"),
                    domain=row["domain"],
                )

    # ---- 4. human-review report ------------------------------------------
    today = datetime.now(timezone.utc).date().isoformat()
    report_lines = [
        "---",
        "type: system-report",
        "---",
        f"# Domain assignment review · {today}",
        "",
        "一次性存量归域（P-D3.1 §4.7）。方法：source 走 LLM 封闭集分类；页面优先按 supporting_sources 传播；低置信一律 inbox。请人工抽查下表，错归的页面手动移动目录并改 frontmatter `domain:` 即可。",
        "",
        f"- dry_run: {dry_run}",
        "",
        "## Sources",
        "",
        "| source | domain | confidence | method |",
        "| --- | --- | --- | --- |",
        *(f"| {r['slug']} | {r['domain']} | {r['confidence']} | {r['method']} |" for r in source_rows),
        "",
        "## Pages",
        "",
        "| page | kind | domain | method |",
        "| --- | --- | --- | --- |",
        *(f"| {r['slug']} | {r['kind']} | {r['domain']} | {r['method']} |" for r in page_rows),
        "",
    ]
    report_path = root / "outputs" / f"domain-assignment-{today}.md"
    if not dry_run:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(report_lines), encoding="utf-8")
        WikiCompiler(root=root).append_log(
            "assign_domains",
            "wiki_repair",
            "completed",
            f"sources={len(source_rows)} pages={len(page_rows)} moved={sum(1 for s, d, *_ in moves if s != d)} report={report_path.as_posix()}",
        )

    domain_distribution = Counter(row["domain"] for row in page_rows)
    return {
        "mode": "assign_domains",
        "root": root.as_posix(),
        "dry_run": dry_run,
        "sources": source_rows,
        "pages": page_rows,
        "pages_moved": sum(1 for s, d, *_ in moves if s != d),
        "domain_distribution": dict(domain_distribution),
        "report": report_path.as_posix() if not dry_run else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    parser.add_argument("--dry-run", action="store_true", help="Print what would update; write nothing.")
    parser.add_argument("--assign-domains", action="store_true", help="One-time domain backfill (P-D3.1 §4.7).")
    parser.add_argument("--relink", action="store_true", help="Replay the Stage B semantic link over existing sources.")
    args = parser.parse_args()

    # align the app settings to the chosen root so the skill file's Domains
    # section (P-D3.2) governs CLI runs exactly like server runs
    from app.core.config import settings  # noqa: PLC0415

    settings.knowledge_base_root = args.root.resolve()

    if args.assign_domains and args.relink:
        raise SystemExit("choose one of --assign-domains / --relink")
    if args.assign_domains:
        summary = run_assign_domains(args.root.resolve(), dry_run=args.dry_run)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(
            f"done: pages={len(summary['pages'])} moved={summary['pages_moved']} "
            f"distribution={summary['domain_distribution']} report={summary['report']}"
        )
        return
    if args.relink:
        summary = run_relink(args.root.resolve(), dry_run=args.dry_run)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(
            f"done: relinked={summary['sources_relinked']} failed={summary['sources_failed']} "
            f"candidates_changed={summary['candidates_changed']}"
        )
        return

    summary = run_repair(args.root.resolve(), dry_run=args.dry_run)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(
        f"done: sources_scanned={summary['sources_scanned']} "
        f"updates_applied={summary['updates_applied']} updates_skipped={summary['updates_skipped']}"
    )


if __name__ == "__main__":
    main()
