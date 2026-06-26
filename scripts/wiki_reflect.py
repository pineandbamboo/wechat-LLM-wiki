#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
from pathlib import Path

def append_log(root: Path, status: str, message: str) -> None:
    log_path = root / "wiki" / "log.md"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        log_path.write_text("---\ntype: system-log\ngraph-excluded: true\n---\n# Log\n", encoding="utf-8")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with log_path.open("a", encoding="utf-8") as f:
        f.write(f"\n{now} | reflect | system | {status} | {message}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="knowledge-base")
    args = ap.parse_args()
    root = Path(args.root)
    out = root / "outputs" / f"gap-report-{datetime.now().strftime('%Y-%m-%d')}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    sources = list((root / "wiki" / "sources").glob("*.md")) if (root / "wiki" / "sources").exists() else []
    concepts = list((root / "wiki" / "concepts").glob("*.md")) if (root / "wiki" / "concepts").exists() else []
    text = f"""---
type: reflect-report
graph-excluded: true
---
# Gap Report

Generated: {datetime.now().isoformat()}

## Stage 0 — Counter Evidence

MVP placeholder. Later use LLM to actively search for contradictory sources before synthesis.

## Stage 1 — Pattern Scan

- Sources: {len(sources)}
- Concepts: {len(concepts)}

## Stage 2 — Deep Synthesis

MVP placeholder.

## Stage 3 — Gap Analysis

- Concepts with source_count=1: TODO
- Frequently mentioned entities without pages: TODO
- Long-open questions: TODO
"""
    out.write_text(text, encoding="utf-8")
    append_log(root, "completed", f"output={out.as_posix()} sources={len(sources)} concepts={len(concepts)}")
    print(f"Wrote {out}")

if __name__ == "__main__":
    main()
