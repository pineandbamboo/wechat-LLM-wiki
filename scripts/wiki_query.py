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
from app.wiki.query import WikiQueryHelper  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a wiki-first, source-grounded query and persist the answer.")
    parser.add_argument("query", help="Question or search prompt.")
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    parser.add_argument("--max-sources", type=int, default=5, help="Maximum source pages to cite.")
    args = parser.parse_args()

    settings.knowledge_base_root = args.root.resolve()
    result = WikiQueryHelper(root=settings.knowledge_base_root).answer(args.query, max_sources=args.max_sources)
    print(
        json.dumps(
            {
                "status": "completed",
                "query": result.query,
                "output": result.output_path.as_posix(),
                "source_slugs": result.source_slugs,
                "related_slugs": result.related_slugs,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
