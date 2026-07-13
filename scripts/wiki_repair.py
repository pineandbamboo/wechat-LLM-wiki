#!/usr/bin/env python3
"""P-D3.0 存量回灌：对已落盘的 source 页重放 update_* 候选动作。

历史上 `apply_safe_creates` 只处理 create_concept/create_entity，
update_concept/update_entity 全部被跳过，导致已建好的 concept/entity 页
永远停留在 source_count=1。本脚本遍历 `<root>/wiki/sources/*.md`，对每个
source 重新调用 `ConceptEntityPlanner.plan_source()`（实时匹配当前 wiki
状态，不信任 frontmatter 里 digest 当时写死的 `matched_slug`——很多目标页
在 digest 时还不存在），只应用其中的 update_concept/update_entity 动作
（复用 candidates.py 的 `apply_safe_creates`，create/merge/promotion 等
动作原样跳过、不触碰）。

Usage:
    python scripts/wiki_repair.py                  # apply for real
    python scripts/wiki_repair.py --dry-run        # preview only, writes nothing
    python scripts/wiki_repair.py --root ./kb
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for path in (ROOT, BACKEND):
    if path.as_posix() not in sys.path:
        sys.path.insert(0, path.as_posix())

from app.wiki.candidates import ConceptEntityPlanAction, ConceptEntityPlanner  # noqa: E402
from app.wiki.compiler import WikiCompiler  # noqa: E402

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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    parser.add_argument("--dry-run", action="store_true", help="Print what would update; write nothing.")
    args = parser.parse_args()

    summary = run_repair(args.root.resolve(), dry_run=args.dry_run)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(
        f"done: sources_scanned={summary['sources_scanned']} "
        f"updates_applied={summary['updates_applied']} updates_skipped={summary['updates_skipped']}"
    )


if __name__ == "__main__":
    main()
