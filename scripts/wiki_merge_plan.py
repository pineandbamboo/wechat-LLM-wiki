#!/usr/bin/env python3
"""P-D3.4 存量自对齐：对现有 concepts/entities 跑一次语义对齐，产出合并计划。

每个页面的标题作为 mention、附注"这是已有页 <slug>"，与同域同类词表对齐；
模型若指向**另一个** slug，即为跨语言/近义重复对（如 ao-di-li-jing-ji-xue-pai
↔ austrian-economics）。自答与 new 都视为"无重复"。另附确定性 near-dup
（token 包含）作为第二信号源。

输出 `<root>/outputs/merge-plan-<date>.md`，**plan-only**：合并本身仍按
AGENTS.md §7 走人工确认流程（redirect 页、wikilink 更新、aliases 合并），
本脚本绝不执行合并。

Usage:
    python scripts/wiki_merge_plan.py [--root ./knowledge-base]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for path in (ROOT, BACKEND):
    if path.as_posix() not in sys.path:
        sys.path.insert(0, path.as_posix())

from dotenv import load_dotenv  # noqa: E402

if __name__ == "__main__":
    load_dotenv(BACKEND / ".env")

from app.digest.linker import (  # noqa: E402
    LinkMention,
    NamespacePage,
    SemanticLinker,
    build_semantic_linker,
    load_namespace,
)
from app.digest.registry import build_digest_provider  # noqa: E402
from app.digest.skill import load_digest_skill  # noqa: E402
from app.wiki.candidates import _find_near_duplicate, WikiPageRef  # noqa: E402


def _is_latin_title(title: str) -> bool:
    letters = [ch for ch in title if ch.isalpha()]
    if not letters:
        return False
    ascii_letters = sum(1 for ch in letters if ch.isascii())
    return ascii_letters / len(letters) > 0.6


def _self_alignment_mentions(pages: list[NamespacePage]) -> list[LinkMention]:
    return [
        LinkMention(
            name=page.title,
            kind="concept" if page.kind == "concept" else "entity",
            description=f"这是已有页 {page.slug} 的标题；若词表中有一页指同一概念（含跨语言），选它；否则答 new",
        )
        for page in pages
    ]


async def _align_group(
    linker: SemanticLinker,
    pages: list[NamespacePage],
    skill_text: str | None,
) -> list[tuple[str, str, str]]:
    """Cross-language duplicate pairs within one kind+domain group.

    Empirical finding (2026-07-15 live run): with the full group as both
    mentions and namespace, the model always answers a title with its own
    slug — instruction-level self-exclusion loses to exact matching. So
    self-exclusion is structural instead: latin-titled pages (the v1
    English duplicates) are the mentions, everything else is the namespace,
    and a hit is a cross-language pair by construction. Same-language
    synonym variants are the near-dup signal's job."""
    mentions_pages = [page for page in pages if _is_latin_title(page.title)]
    namespace = [page for page in pages if not _is_latin_title(page.title)]
    if not mentions_pages or not namespace:
        return []
    by_title = {page.title: page for page in mentions_pages}
    result = await linker.link(
        _self_alignment_mentions(mentions_pages), namespace, skill_text=skill_text
    )
    if result is None:
        return []
    pairs: list[tuple[str, str, str]] = []
    for title, alignment in result.alignments.items():
        page = by_title.get(title)
        if page is None or alignment.decision != "existing" or not alignment.slug:
            continue
        if alignment.slug == page.slug:
            continue
        pairs.append((page.slug, alignment.slug, "semantic-link"))
    return pairs


def _near_dup_pairs(pages: list[NamespacePage]) -> list[tuple[str, str, str]]:
    refs = [
        WikiPageRef(slug=p.slug, title=p.title, aliases=p.aliases, path=Path(p.slug), domain=p.domain)
        for p in pages
    ]
    pairs = []
    for index, page in enumerate(refs):
        others = refs[:index] + refs[index + 1:]
        near = _find_near_duplicate(page.title, others)
        if near is not None:
            pairs.append((page.slug, near.slug, "near-dup"))
    return pairs


def _dedupe_pairs(pairs: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    seen: set[frozenset[str]] = set()
    unique = []
    for a, b, reason in pairs:
        key = frozenset((a, b))
        if key in seen:
            continue
        seen.add(key)
        unique.append((a, b, reason))
    return unique


def run_merge_plan(root: Path, *, linker: SemanticLinker | None = None) -> dict:
    wiki_root = root / "wiki"
    namespace = load_namespace(wiki_root)
    if not namespace:
        raise SystemExit(f"empty namespace under {wiki_root}")
    if linker is None:
        linker = build_semantic_linker(build_digest_provider())
        if linker is None:
            raise SystemExit("no configured LLM provider: set MODEL_API_KEY in backend/.env")
    skill = load_digest_skill(wiki_root)
    by_page = {page.slug: page for page in namespace}

    groups: dict[tuple[str, str | None], list[NamespacePage]] = defaultdict(list)
    for page in namespace:
        groups[(page.kind, page.domain)].append(page)

    pairs: list[tuple[str, str, str]] = []
    for (kind, domain), pages in sorted(groups.items(), key=lambda item: (item[0][0], str(item[0][1]))):
        pairs.extend(asyncio.run(_align_group(linker, pages, skill.text if skill else None)))
        pairs.extend(_near_dup_pairs(pages))
    pairs = _dedupe_pairs(pairs)

    today = datetime.now(timezone.utc).date().isoformat()
    lines = [
        "---",
        "type: system-report",
        "---",
        f"# Merge plan (plan-only) · {today}",
        "",
        "P-D3.4 存量自对齐产出的合并候选对。执行合并前必须按 AGENTS.md §7 人工确认：",
        "保留 redirect 页、更新全部 wikilinks、合并 aliases 与 Evolution Log、写 log。",
        "本文件只是计划，未做任何修改。",
        "",
        "| A | B | 信号 | A 标题 | B 标题 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for a, b, reason in pairs:
        title_a = by_page[a].title if a in by_page else a
        title_b = by_page[b].title if b in by_page else b
        lines.append(f"| {a} | {b} | {reason} | {title_a} | {title_b} |")
    if not pairs:
        lines.append("| — | — | 无候选对 | — | — |")
    report_path = root / "outputs" / f"merge-plan-{today}.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "pages": len(namespace),
        "pairs": [{"a": a, "b": b, "reason": reason} for a, b, reason in pairs],
        "report": report_path.as_posix(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    args = parser.parse_args()
    from app.core.config import settings  # noqa: PLC0415

    settings.knowledge_base_root = args.root.resolve()
    summary = run_merge_plan(args.root.resolve())
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"done: pages={summary['pages']} pairs={len(summary['pairs'])} report={summary['report']}")


if __name__ == "__main__":
    main()
