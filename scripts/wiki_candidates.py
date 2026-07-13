#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if ROOT.as_posix() not in sys.path:
    sys.path.insert(0, ROOT.as_posix())
if BACKEND.as_posix() not in sys.path:
    sys.path.insert(0, BACKEND.as_posix())

from app.core.config import settings  # noqa: E402
from app.wiki.candidates import ConceptEntityPlanner  # noqa: E402
from scripts.wiki_lint import collect_issues  # noqa: E402


def _lint_or_exit(root: Path, *, label: str) -> None:
    _, issues = collect_issues(root)
    if issues:
        sample = "; ".join(f"{kind}: {path}: {message}" for kind, path, message in issues[:5])
        raise SystemExit(f"{label} lint failed with {len(issues)} issue(s): {sample}")


def _plan(args: argparse.Namespace) -> None:
    settings.knowledge_base_root = args.root.resolve()
    planner = ConceptEntityPlanner(root=settings.knowledge_base_root)
    plan = planner.plan_source(args.source)
    output = planner.save_plan(plan)
    print(
        json.dumps(
            {"status": "planned", "output": output.as_posix(), "plan": plan.to_dict()},
            ensure_ascii=False,
            indent=2,
        )
    )


def _apply_safe_creates(args: argparse.Namespace) -> None:
    settings.knowledge_base_root = args.root.resolve()
    _lint_or_exit(settings.knowledge_base_root, label="pre-apply")
    planner = ConceptEntityPlanner(root=settings.knowledge_base_root)
    plan = planner.plan_source(args.source)
    output = planner.save_plan(plan)
    result = planner.apply_safe_creates(plan)
    _lint_or_exit(settings.knowledge_base_root, label="post-apply")
    print(
        json.dumps(
            {
                "status": "applied",
                "plan_output": output.as_posix(),
                "created_paths": [path.as_posix() for path in result.created_paths],
                "updated_paths": [path.as_posix() for path in result.updated_paths],
                "skipped_actions": [action.to_dict() for action in result.skipped_actions],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Plan or apply P2.1 concept/entity candidate lifecycle actions.")
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    plan_parser = subparsers.add_parser("plan", help="Emit a dry-run concept/entity maintenance plan.")
    plan_parser.add_argument("source", type=Path, help="Source page path, filename, or slug under wiki/sources.")
    plan_parser.set_defaults(func=_plan)

    apply_parser = subparsers.add_parser(
        "apply-safe-creates",
        help=(
            "Apply safe low-confidence create actions and deterministic updates to existing "
            "pages (supporting_sources/source_count/updated/Source Evidence); merge and "
            "confidence promotion remain plan-only."
        ),
    )
    apply_parser.add_argument("source", type=Path, help="Source page path, filename, or slug under wiki/sources.")
    apply_parser.set_defaults(func=_apply_safe_creates)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
