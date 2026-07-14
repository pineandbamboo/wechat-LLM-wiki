#!/usr/bin/env python3
"""Idempotently upgrade existing source pages to wikilinked candidate sections.

Re-renders the "Concepts Extracted" / "Entities Extracted" sections from the
structured ``digest_candidates`` frontmatter, so pages digested before
P-Graph.1 gain Obsidian-compatible ``[[slug|名称]]`` links. Only the Wiki
layer is touched; Raw packages are never modified. Personal-writing sources
keep plain text by design.

Usage:
    python scripts/wiki_relink.py                 # all source pages
    python scripts/wiki_relink.py slug-a slug-b   # specific pages
    python scripts/wiki_relink.py --root ./kb --dry-run
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for path in (ROOT, BACKEND):
    if path.as_posix() not in sys.path:
        sys.path.insert(0, path.as_posix())

import yaml  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.digest.models import StructuredDigestCandidate  # noqa: E402
from app.digest.service import _format_candidates, _replace_section  # noqa: E402
from app.wiki.compiler import WikiCompiler  # noqa: E402


def relink_source(path: Path) -> bool:
    """Rewrite candidate sections of one source page. Returns True if changed."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return False
    try:
        _, fm_text, body = text.split("---", 2)
        frontmatter = yaml.safe_load(fm_text) or {}
    except (ValueError, yaml.YAMLError):
        print(f"skip (malformed frontmatter): {path.name}", file=sys.stderr)
        return False
    raw_candidates = frontmatter.get("digest_candidates") or []
    if not raw_candidates:
        return False
    candidates = []
    for item in raw_candidates:
        if not isinstance(item, dict):
            continue
        try:
            candidates.append(StructuredDigestCandidate.model_validate(item))
        except Exception:
            print(f"skip malformed candidate in {path.name}", file=sys.stderr)
    if not candidates:
        return False
    linkable = frontmatter.get("source_type") != "personal-writing"
    concepts = [c for c in candidates if c.kind == "concept"]
    entities = [c for c in candidates if c.kind == "entity"]
    new_body = _replace_section(body, "Concepts Extracted", _format_candidates(concepts, linkable=linkable))
    new_body = _replace_section(new_body, "Entities Extracted", _format_candidates(entities, linkable=linkable))
    if new_body == body:
        return False
    path.write_text("---" + fm_text + "---" + new_body, encoding="utf-8")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slugs", nargs="*", help="source slugs to relink; default: all")
    parser.add_argument("--root", type=Path, default=None, help="knowledge base root")
    parser.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    args = parser.parse_args()

    root = (args.root or settings.knowledge_base_root).resolve()
    sources_dir = root / "wiki" / "sources"
    if not sources_dir.exists():
        raise SystemExit(f"sources directory not found: {sources_dir}")

    if args.slugs:
        paths = [sources_dir / f"{slug}.md" for slug in args.slugs]
        missing = [p for p in paths if not p.exists()]
        if missing:
            raise SystemExit("source page not found: " + ", ".join(p.name for p in missing))
    else:
        paths = sorted(sources_dir.glob("*.md"))

    changed = []
    for path in paths:
        if args.dry_run:
            text = path.read_text(encoding="utf-8")
            if "digest_candidates" in text and "[[" not in text.split("## Concepts Extracted", 1)[-1][:400]:
                print(f"would relink: {path.name}")
            continue
        if relink_source(path):
            changed.append(path)
            print(f"relinked: {path.name}")

    if changed and not args.dry_run:
        compiler = WikiCompiler(root=root)
        compiler.append_log(
            "relink",
            "wiki_relink",
            "completed",
            f"pages={len(changed)} wikilinked candidate sections",
        )
    print(f"done: {len(changed)} page(s) updated")


if __name__ == "__main__":
    main()
