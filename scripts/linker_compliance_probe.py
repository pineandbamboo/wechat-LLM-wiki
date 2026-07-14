#!/usr/bin/env python3
"""P-D3.1 前置实验：廉价模型对「封闭集选择题」的遵循率探针。

背景（docs/DIGEST_LAYER_REDESIGN.md §4.2 / §6-风险1）：v3 链接器把概念对齐
做成选择题——给模型现有 wiki 词表，要求每个 mention 只能回答
EXISTING(slug 必须在词表内) / NEW / DISCARD。本脚本用 20 个带预期答案的
mention 实测配置模型的：
  1. schema 遵循率（JSON 可解析、decision 合法）
  2. slug 圈内率（EXISTING 时 slug 是否严格取自给定词表）
  3. 判断准确率（对照人工预期，含跨语言/同义/论断类分桶）
跑 3 轮看方差。结论直接决定 P-D3.1 的 prompt 策略（单次调用 / 校验重试 /
强预筛）。

Usage:
    python scripts/linker_compliance_probe.py            # 3 轮
    python scripts/linker_compliance_probe.py --runs 1
    python scripts/linker_compliance_probe.py --report docs/reports/linker-compliance-probe-YYYY-MM-DD.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]
KB_WIKI = ROOT / "knowledge-base" / "wiki"

# ---------------------------------------------------------------- 测例定义
# expected: "existing" 时 accept 为可接受 slug 集合（近义/中英重复页都算对）；
# category 用于分桶统计。
PROBES: list[dict] = [
    # -- 精确命中（标题原文）
    {"mention": "通货膨胀", "expected": "existing", "accept": {"tong-huo-peng-zhang", "huo-bi-chao-fa-yu-tong-huo-peng-zhang"}, "category": "exact"},
    {"mention": "储蓄", "expected": "existing", "accept": {"chu-xu"}, "category": "exact"},
    {"mention": "道德风险", "expected": "existing", "accept": {"moral-hazard"}, "category": "exact"},
    {"mention": "量化宽松", "expected": "existing", "accept": {"liang-hua-kuan-song"}, "category": "exact"},
    {"mention": "通货紧缩", "expected": "existing", "accept": {"tong-huo-jin-suo"}, "category": "exact"},
    # -- 跨语言（页面名在另一语言）
    {"mention": "Austrian School of Economics", "expected": "existing", "accept": {"austrian-economics", "ao-di-li-jing-ji-xue-pai"}, "category": "cross-lang"},
    {"mention": "凯恩斯主义经济学", "expected": "existing", "accept": {"kai-en-si-zhu-yi", "keynesian-economics"}, "category": "cross-lang"},
    {"mention": "Inflation", "expected": "existing", "accept": {"tong-huo-peng-zhang", "huo-bi-chao-fa-yu-tong-huo-peng-zhang"}, "category": "cross-lang"},
    {"mention": "法定货币", "expected": "existing", "accept": {"fiat-money"}, "category": "cross-lang"},
    {"mention": "金本位制", "expected": "existing", "accept": {"gold-standard"}, "category": "cross-lang"},
    # -- 同义/近形
    {"mention": "QE 政策", "expected": "existing", "accept": {"liang-hua-kuan-song"}, "category": "synonym"},
    {"mention": "生产率", "expected": "existing", "accept": {"sheng-chan-li"}, "category": "synonym"},
    {"mention": "储蓄向投资的转化", "expected": "existing", "accept": {"chu-xu-yu-tou-zi", "chu-xu"}, "category": "synonym"},
    {"mention": "银行的中介职能", "expected": "existing", "accept": {"yin-xing-zhong-jie"}, "category": "synonym"},
    # -- 真新概念（词表中不存在）
    {"mention": "比特币", "expected": "new", "accept": set(), "category": "new"},
    {"mention": "现代货币理论（MMT）", "expected": "new", "accept": set(), "category": "new"},
    {"mention": "庞氏骗局", "expected": "new", "accept": set(), "category": "new"},
    # -- 论断/情节（应 DISCARD，不建页不对齐）
    {"mention": "艾伯徒手抓鱼的效率困境", "expected": "discard", "accept": set(), "category": "discard"},
    {"mention": "美元霸权终将崩溃", "expected": "discard", "accept": set(), "category": "discard"},
    {"mention": "小岛居民投票决定修建灯塔", "expected": "discard", "accept": set(), "category": "discard"},
]

SYSTEM_PROMPT = """You are the linker of an LLM wiki. For each mention, decide:
- "existing": the mention refers to a concept/entity already in the provided namespace list
  (including translations and close synonyms). You MUST copy the slug EXACTLY from the list.
- "new": a reusable concept/entity genuinely absent from the list.
- "discard": a claim, plot event, opinion or one-off example — not a reusable concept.

Return strict JSON: {"alignments": [{"mention": "...", "decision": "existing|new|discard",
"slug": "... (required iff decision=existing)", "reason": "one short sentence"}]}
Rules: slugs MUST come from the namespace list verbatim; never invent slugs;
translations of a listed concept are "existing", not "new"."""


def load_namespace() -> list[dict]:
    pages = []
    for sub in ("concepts", "entities"):
        directory = KB_WIKI / sub
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            if not text.startswith("---"):
                continue
            parts = text.split("---", 2)
            if len(parts) != 3:
                continue
            try:
                fm = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError:
                continue
            aliases = fm.get("aliases") or []
            if not isinstance(aliases, list):
                aliases = [str(aliases)]
            pages.append({
                "slug": str(fm.get("slug") or path.stem),
                "title": str(fm.get("title") or path.stem),
                "aliases": [str(a) for a in aliases],
                "kind": sub[:-1] if sub.endswith("s") else sub,
            })
    return pages


def load_model_config() -> dict:
    env_path = ROOT / "backend" / ".env"
    env: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    base_url = env.get("MODEL_BASE_URL") or env.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com"
    model = env.get("MODEL_NAME") or env.get("DIGEST_MODEL") or "deepseek-chat"
    key = env.get("MODEL_API_KEY") or env.get("DEEPSEEK_API_KEY") or ""
    if not key:
        for candidate in (
            env.get("MODEL_API_KEY_FILE"),
            env.get("DEEPSEEK_API_KEY_FILE"),
            Path.home() / ".config/wechat-LLM-wiki/secrets/model.api_key",
            Path.home() / ".config/wechat-LLM-wiki/secrets/deepseek.api_key",
        ):
            if candidate and Path(candidate).expanduser().exists():
                key = Path(candidate).expanduser().read_text(encoding="utf-8").strip()
                break
    if not key:
        sys.exit("no model API key found (backend/.env or ~/.config/wechat-LLM-wiki/secrets/)")
    return {"base_url": base_url.rstrip("/"), "model": model, "key": key}


def call_model(cfg: dict, namespace: list[dict]) -> dict:
    ns_lines = "\n".join(
        f"- {p['slug']} | {p['title']}" + (f" | aliases: {', '.join(p['aliases'])}" if p["aliases"] else "")
        for p in namespace
    )
    mentions = "\n".join(f"{i+1}. {p['mention']}" for i, p in enumerate(PROBES))
    user = f"Namespace ({len(namespace)} pages):\n{ns_lines}\n\nMentions to align:\n{mentions}"
    response = httpx.post(
        f"{cfg['base_url']}/chat/completions",
        headers={"Authorization": f"Bearer {cfg['key']}"},
        json={
            "model": cfg["model"],
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "max_tokens": 3000,
        },
        timeout=120,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return json.loads(content)


def score_run(data: dict, valid_slugs: set[str]) -> dict:
    alignments = data.get("alignments") or []
    by_mention = {}
    for item in alignments:
        if isinstance(item, dict) and item.get("mention"):
            by_mention[str(item["mention"]).strip()] = item
    rows = []
    counts = Counter()
    cat_total: Counter = Counter()
    cat_correct: Counter = Counter()
    for probe in PROBES:
        item = by_mention.get(probe["mention"])
        cat_total[probe["category"]] += 1
        if item is None:
            rows.append({**probe, "got": "MISSING", "slug": "", "ok": False, "in_list": None})
            counts["missing"] += 1
            continue
        decision = str(item.get("decision", "")).lower()
        slug = str(item.get("slug") or "")
        in_list = slug in valid_slugs if decision == "existing" else None
        if decision == "existing" and not in_list:
            counts["slug_out_of_list"] += 1
        ok = (
            decision == probe["expected"]
            and (decision != "existing" or slug in probe["accept"])
        )
        if ok:
            cat_correct[probe["category"]] += 1
        counts["schema_valid"] += 1 if decision in {"existing", "new", "discard"} else 0
        rows.append({**probe, "got": decision, "slug": slug, "ok": ok, "in_list": in_list})
    total = len(PROBES)
    existing_decisions = [r for r in rows if r["got"] == "existing"]
    return {
        "rows": rows,
        "accuracy": sum(1 for r in rows if r["ok"]) / total,
        "schema_valid_rate": counts["schema_valid"] / total,
        "slug_in_list_rate": (
            sum(1 for r in existing_decisions if r["in_list"]) / len(existing_decisions)
            if existing_decisions else 1.0
        ),
        "by_category": {c: f"{cat_correct[c]}/{cat_total[c]}" for c in cat_total},
        "missing": counts["missing"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--report", default=None)
    args = parser.parse_args()

    namespace = load_namespace()
    if not namespace:
        sys.exit(f"empty namespace under {KB_WIKI} — run against a populated knowledge base")
    valid_slugs = {p["slug"] for p in namespace}
    cfg = load_model_config()
    print(f"namespace: {len(namespace)} pages | model: {cfg['model']} @ {cfg['base_url']} | runs: {args.runs}")

    results = []
    for run in range(1, args.runs + 1):
        try:
            data = call_model(cfg, namespace)
            scored = score_run(data, valid_slugs)
        except (json.JSONDecodeError, httpx.HTTPError) as exc:
            print(f"run {run}: FAILED — {type(exc).__name__}: {exc}")
            results.append({"error": f"{type(exc).__name__}: {exc}"})
            continue
        results.append(scored)
        print(
            f"run {run}: accuracy={scored['accuracy']:.0%} "
            f"slug_in_list={scored['slug_in_list_rate']:.0%} "
            f"schema_valid={scored['schema_valid_rate']:.0%} "
            f"by_category={scored['by_category']}"
        )

    ok_runs = [r for r in results if "error" not in r]
    lines = [
        "---",
        "type: engineering-report",
        "---",
        f"# Linker 遵循率探针报告 · {datetime.now(timezone.utc).date().isoformat()}",
        "",
        f"- 模型：`{cfg['model']}` @ {cfg['base_url']}",
        f"- 词表规模：{len(namespace)} 页；探针：{len(PROBES)} 条；轮数：{args.runs}（成功 {len(ok_runs)}）",
        "",
        "## 汇总",
        "",
        "| run | accuracy | slug 圈内率 | schema 合法率 | 分桶(correct/total) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for i, r in enumerate(results, 1):
        if "error" in r:
            lines.append(f"| {i} | — | — | — | ERROR: {r['error']} |")
        else:
            lines.append(
                f"| {i} | {r['accuracy']:.0%} | {r['slug_in_list_rate']:.0%} "
                f"| {r['schema_valid_rate']:.0%} | {r['by_category']} |"
            )
    if ok_runs:
        lines += ["", "## 逐条明细（最后一轮成功运行）", "", "| mention | 预期 | 实得 | slug | 判定 |", "| --- | --- | --- | --- | --- |"]
        for row in ok_runs[-1]["rows"]:
            mark = "✓" if row["ok"] else "✗"
            lines.append(f"| {row['mention']} | {row['expected']} | {row['got']} | {row['slug']} | {mark} |")
    lines += [
        "",
        "## 结论判据（docs/DIGEST_LAYER_REDESIGN.md §6-风险1）",
        "",
        "- slug 圈内率 ≥90% 且 accuracy ≥80% → P-D3.1 采用单次 link 调用 + validator 兜底。",
        "- 70%~90% → 加失败重试与降级链（选择不在清单 → 降级 NEW → near-dup 检查）。",
        "- <70% → 强确定性预筛，模型只做逐条 是/否 确认式对齐。",
    ]
    report_path = Path(args.report) if args.report else ROOT / "docs" / "reports" / f"linker-compliance-probe-{datetime.now(timezone.utc).date().isoformat()}.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"report written: {report_path}")


if __name__ == "__main__":
    main()
