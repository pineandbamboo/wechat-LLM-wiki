#!/usr/bin/env python3
"""P-D3.1 重放基准：对现有 source 全量重放 plan（不写库），量化 digest 好不好用。

统计四个回归指标（docs/DIGEST_LAYER_REDESIGN.md §5 评估基线）：
  1. 每 source 计划动作分布（update / create / merge / skip / cross-domain）
  2. update/create 比（v2 基线为 0——update 全部被跳过）
  3. 近重复新建对数：计划中的 create 之间、以及 create 与既有页之间的
     near-dup 对（目标 → 0；对齐由语义链接器负责）
  4. 归域分布（source 与计划 create 的 domain 直方图）

只读：plan_source 不落任何页面。报告写入 `<root>/outputs/`。

Usage:
    python scripts/wiki_replay_benchmark.py [--root ./knowledge-base]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for path in (ROOT, BACKEND):
    if path.as_posix() not in sys.path:
        sys.path.insert(0, path.as_posix())

from dotenv import load_dotenv  # noqa: E402

# CLI-only (see wiki_repair.py): importing this module must not mutate
# os.environ for the surrounding process.
if __name__ == "__main__":
    load_dotenv(BACKEND / ".env")

from app.wiki.candidates import (  # noqa: E402
    ConceptEntityPlanner,
    _find_near_duplicate,
    _tokens,
)


def _near_pair(name_a: str, name_b: str) -> bool:
    tokens_a, tokens_b = _tokens(name_a), _tokens(name_b)
    return len(tokens_a & tokens_b) >= 2 and (tokens_a <= tokens_b or tokens_b <= tokens_a)


def run_benchmark(root: Path) -> dict:
    sources_dir = root / "wiki" / "sources"
    if not sources_dir.exists():
        raise SystemExit(f"sources directory not found: {sources_dir}")
    planner = ConceptEntityPlanner(root=root)

    per_source: list[dict] = []
    action_totals: Counter[str] = Counter()
    creates: list[dict] = []
    source_domains: Counter[str] = Counter()
    for source_path in sorted(sources_dir.glob("*.md")):
        plan = planner.plan_source(source_path)
        counts = Counter(action.action for action in plan.actions)
        action_totals.update(counts)
        for action in plan.actions:
            if action.action in {"create_concept", "create_entity"}:
                creates.append(
                    {
                        "name": action.candidate_name,
                        "slug": action.target_slug,
                        "kind": action.kind,
                        "domain": action.domain,
                        "source": plan.source_slug,
                    }
                )
        domain = None
        for action in plan.actions:
            domain = action.domain or domain
        source_domains[domain or "(none)"] += 1
        per_source.append({"source": plan.source_slug, "actions": dict(counts)})

    # near-dup pairs among planned creates (same kind, evidence-scoped domain)
    create_pairs = [
        (a["slug"], b["slug"])
        for a, b in combinations(creates, 2)
        if a["kind"] == b["kind"]
        and (a["domain"] is None or b["domain"] is None or a["domain"] == b["domain"])
        and (a["slug"] == b["slug"] or _near_pair(a["name"], b["name"]))
    ]
    # near-dup pairs between planned creates and existing pages: the planner
    # downgrades these to needs_user_merge, so anything here is a regression
    existing_pairs = []
    pages_by_kind = {kind: planner._load_pages(kind) for kind in ("concept", "entity")}
    for create in creates:
        pages = [
            page
            for page in pages_by_kind[create["kind"]]
            if create["domain"] is None or page.domain is None or page.domain == create["domain"]
        ]
        near = _find_near_duplicate(create["name"], pages)
        if near is not None:
            existing_pairs.append((create["slug"], near.slug))

    updates = action_totals["update_concept"] + action_totals["update_entity"]
    creates_n = action_totals["create_concept"] + action_totals["create_entity"]
    summary = {
        "root": root.as_posix(),
        "sources": len(per_source),
        "actions": dict(action_totals),
        "updates": updates,
        "creates": creates_n,
        "update_create_ratio": round(updates / creates_n, 2) if creates_n else None,
        "near_duplicate_pairs": {
            "among_planned_creates": create_pairs,
            "against_existing_pages": existing_pairs,
            "total": len(create_pairs) + len(existing_pairs),
        },
        "source_domain_distribution": dict(source_domains),
        "create_domain_distribution": dict(Counter(c["domain"] or "(none)" for c in creates)),
        "per_source": per_source,
    }

    today = datetime.now(timezone.utc).date().isoformat()
    report_path = root / "outputs" / f"replay-benchmark-{today}.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "---",
        "type: system-report",
        "---",
        f"# Replay benchmark · {today}",
        "",
        "P-D3.1 重放基准（plan-only，不落库）。v2 基线：update/create = 0（update 全部被跳过）、近重复新建对随每次摄入累积。",
        "",
        f"- sources: {summary['sources']}",
        f"- updates: {updates} / creates: {creates_n} → update/create = {summary['update_create_ratio']}",
        f"- 近重复对: {summary['near_duplicate_pairs']['total']} "
        f"(creates 之间 {len(create_pairs)}, 对既有页 {len(existing_pairs)})",
        f"- source 归域: {summary['source_domain_distribution']}",
        f"- create 归域: {summary['create_domain_distribution']}",
        "",
        "## Actions by source",
        "",
        "| source | actions |",
        "| --- | --- |",
        *(f"| {row['source']} | {row['actions']} |" for row in per_source),
        "",
    ]
    report_path.write_text("\n".join(lines), encoding="utf-8")
    summary["report"] = report_path.as_posix()
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT / "knowledge-base", help="Knowledge base root.")
    args = parser.parse_args()
    from app.core.config import settings  # noqa: PLC0415

    settings.knowledge_base_root = args.root.resolve()
    summary = run_benchmark(args.root.resolve())
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
