#!/usr/bin/env python3
"""Manual CLI for the wiki lint (core lives in app/wiki/lint.py so the
ingest pipeline can auto-trigger the same checks every N ingests, P-D3.5)."""
import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _path in (_ROOT, _ROOT / "backend"):
    if _path.as_posix() not in sys.path:
        sys.path.insert(0, _path.as_posix())

from app.wiki.lint import (  # noqa: E402,F401  (re-exported for tests/back-compat)
    RE_WIKILINK,
    append_log,
    collect_issues,
    is_template_path,
    read_frontmatter,
    wikilink_scan_body,
    write_report,
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="knowledge-base")
    args = ap.parse_args()
    root = Path(args.root)
    from app.core.config import settings  # noqa: PLC0415

    settings.knowledge_base_root = root.resolve()
    files, issues = collect_issues(root)
    out = write_report(root, files, issues)
    append_log(root, "completed", f"output={out.as_posix()} issues={len(issues)}")
    print(f"Wrote {out}. Issues: {len(issues)}")


if __name__ == "__main__":
    main()
