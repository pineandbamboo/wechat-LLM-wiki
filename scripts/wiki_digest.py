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
from app.digest.service import DigestService  # noqa: E402


async def _run(args: argparse.Namespace) -> None:
    settings.knowledge_base_root = args.root.resolve()
    source = args.source
    if not source.is_absolute():
        source = settings.knowledge_base_root / "wiki" / "sources" / source
    if source.suffix != ".md":
        source = source.with_suffix(".md")
    if not source.exists():
        raise SystemExit(f"Source page not found: {source}")

    result = await DigestService().digest_source_page(source, force=args.force)
    print(json.dumps({
        "status": result.status,
        "source_path": result.source_path.as_posix(),
        "content_sha256": result.content_sha256,
        "model": result.model,
        "warnings": result.warnings,
    }, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run LLM-first digest for a source page.")
    parser.add_argument("source", type=Path, help="Source page path, filename, or slug under wiki/sources.")
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    parser.add_argument("--force", action="store_true", help="Re-run even when digest_content_sha256 is unchanged.")
    args = parser.parse_args()
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
