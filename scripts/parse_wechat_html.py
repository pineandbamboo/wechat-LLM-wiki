#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if BACKEND.as_posix() not in sys.path:
    sys.path.insert(0, BACKEND.as_posix())

from app.adapters.wechat_article.adapter import WeChatArticleAdapter  # noqa: E402


async def _run(source_url: str, html_path: Path, output: Path | None) -> None:
    raw_dir = Path(tempfile.mkdtemp(prefix="wechat-saved-html-"))
    adapter = WeChatArticleAdapter(fetch_strategies=[])
    parsed = await adapter.fetch_from_html_path(source_url, html_path, raw_dir)
    markdown = parsed.markdown or ""
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(markdown, encoding="utf-8")
        print(output)
    else:
        print(markdown)


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse a saved WeChat article HTML file into Markdown.")
    parser.add_argument("html_path", type=Path)
    parser.add_argument("--source-url", required=True, help="Original mp.weixin.qq.com/s article URL.")
    parser.add_argument("-o", "--output", type=Path, help="Markdown output path. Defaults to stdout.")
    args = parser.parse_args()
    asyncio.run(_run(args.source_url, args.html_path, args.output))


if __name__ == "__main__":
    main()
