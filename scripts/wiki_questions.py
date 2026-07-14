#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if BACKEND.as_posix() not in sys.path:
    sys.path.insert(0, BACKEND.as_posix())

from app.core.config import settings  # noqa: E402
from app.wiki.questions import QuestionMatcher  # noqa: E402


def _check(args: argparse.Namespace) -> None:
    settings.knowledge_base_root = args.root.resolve()
    matcher = QuestionMatcher(root=settings.knowledge_base_root)
    result = matcher.check_source(args.source, write=args.write)
    if args.write:
        matcher.append_log(
            "completed",
            f"source={result.source_slug} matches={len(result.matches)} open_questions={len(result.open_questions)}",
        )
    print(json.dumps({"status": "completed", "result": result.to_dict()}, ensure_ascii=False, indent=2))


def _check_all(args: argparse.Namespace) -> None:
    settings.knowledge_base_root = args.root.resolve()
    matcher = QuestionMatcher(root=settings.knowledge_base_root)
    sources = sorted((settings.knowledge_base_root / "wiki" / "sources").glob("*.md"))
    results = [matcher.check_source(source, write=args.write) for source in sources]
    if args.write:
        matcher.append_log(
            "completed",
            f"sources={len(results)} matches={sum(len(result.matches) for result in results)}",
        )
    print(
        json.dumps(
            {
                "status": "completed",
                "sources": len(results),
                "matches": sum(len(result.matches) for result in results),
                "results": [result.to_dict() for result in results],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Check source pages against wiki/QUESTIONS.md open questions.")
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("check", help="Check one source page.")
    check_parser.add_argument("source", type=Path, help="Source page path, filename, or slug under wiki/sources.")
    check_parser.add_argument("--write", action="store_true", help="Write question_matches back to the source page.")
    check_parser.set_defaults(func=_check)

    all_parser = subparsers.add_parser("check-all", help="Check all source pages.")
    all_parser.add_argument("--write", action="store_true", help="Write question_matches back to source pages.")
    all_parser.set_defaults(func=_check_all)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
