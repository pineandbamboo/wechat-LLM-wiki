#!/usr/bin/env python3
import argparse
from pathlib import Path

SYSTEM_FILES = {
    "wiki/index.md": "---\ntype: system-index\ngraph-excluded: true\n---\n# Index\n\n## Recent Sources\n\n## Key Concepts\n\n## Key Entities\n\n## Recent Synthesis\n\n## Open Questions\n",
    "wiki/log.md": "---\ntype: system-log\ngraph-excluded: true\n---\n# Log\n",
    "wiki/overview.md": "---\ntype: system-overview\ngraph-excluded: true\n---\n# Overview\n\n## Knowledge Base Health Dashboard\n\n| Metric | Value |\n|---|---:|\n| Sources | 0 |\n| Concepts | 0 |\n| Entities | 0 |\n| Open Questions | 0 |\n| Failed Sync | 0 |\n",
    "wiki/QUESTIONS.md": "---\ntype: system-questions\ngraph-excluded: true\n---\n# Questions\n\n## Open Questions\n\n## Resolved Questions\n",
}

DIRS = [
    "raw/wechat_article", "raw/bilibili", "raw/xiaohongshu", "raw/douyin", "raw/web", "raw/images", "raw/videos", "raw/transcripts", "raw/notes", "raw/personal", "raw/uploads",
    "wiki/sources", "wiki/concepts", "wiki/entities", "wiki/synthesis", "wiki/templates", "outputs", "archive"
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="knowledge-base")
    args = ap.parse_args()
    root = Path(args.root)
    for d in DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
    for path, content in SYSTEM_FILES.items():
        p = root / path
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
    print(f"Initialized knowledge base at {root.resolve()}")

if __name__ == "__main__":
    main()
