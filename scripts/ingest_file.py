#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if BACKEND.as_posix() not in sys.path:
    sys.path.insert(0, BACKEND.as_posix())

from app.core.config import settings  # noqa: E402
from app.db import init_db  # noqa: E402
from app.ingest.processor import IngestProcessor  # noqa: E402
from app.repositories.items import ItemRepository  # noqa: E402


async def _run(args: argparse.Namespace) -> None:
    source = args.file.expanduser().resolve()
    if not source.exists() or not source.is_file():
        raise SystemExit(f"File not found: {source}")

    settings.knowledge_base_root = args.root.resolve()
    settings.database_url = f"sqlite:///{args.database.resolve()}"
    init_db()

    repo = ItemRepository()
    item = repo.create(
        original_url=None,
        text=None,
        note=args.note,
        tags=args.tag,
        payload_path=source.as_posix(),
    )
    if not args.no_process:
        item = await IngestProcessor(repo).process(item.id)

    print(json.dumps(item.model_dump(mode="json"), ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a local document file through the RawPackage/Wiki pipeline.")
    parser.add_argument("file", type=Path, help="Local file path. PDF is the verified P1.3 path.")
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    parser.add_argument("--database", type=Path, default=ROOT / "backend" / "data" / "app.db", help="SQLite database path.")
    parser.add_argument("--note", default=None, help="Optional user note.")
    parser.add_argument("--tag", action="append", default=[], help="Tag to attach. Can be repeated.")
    parser.add_argument("--no-process", action="store_true", help="Create the item but do not process it.")
    args = parser.parse_args()
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
