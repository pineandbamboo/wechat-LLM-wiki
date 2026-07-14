"""P-D3.5: the six drift checks and the every-N-ingests auto-trigger.
P-D3.4: the plan-only self-alignment merge plan."""

from pathlib import Path

import pytest
import yaml

from app.core.config import settings
from app.digest.linker import LinkAlignment, LinkResult
from app.wiki.lint import collect_issues, maybe_autolint
from scripts.wiki_merge_plan import run_merge_plan


@pytest.fixture(autouse=True)
def _pinned_domain_vocabulary(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "finance:金融投资,tech:技术")


def _write(path: Path, frontmatter: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body,
        encoding="utf-8",
    )


def _concept(root: Path, slug: str, title: str, *, domain: str | None = None, updated: str = "2026-07-14", **extra) -> Path:
    directory = root / "wiki" / "concepts"
    if domain:
        directory = directory / domain
    frontmatter = {
        "type": "concept",
        "title": title,
        "slug": slug,
        **({"domain": domain} if domain else {}),
        "updated": updated,
        "confidence": "low",
        "review_status": "candidate",
        **extra,
    }
    path = directory / f"{slug}.md"
    _write(path, frontmatter, f"# {title}\n\n## Definition\n\n{title}的定义，足够长以避免 stub 提示。" + "填充" * 30 + "\n")
    return path


def _index(root: Path, lines: list[str]) -> None:
    _write(
        root / "wiki" / "index.md",
        {"type": "system-index", "graph-excluded": True},
        "# Index\n\n## Recent Sources\n\n## Key Concepts\n\n" + "\n".join(lines) + "\n",
    )


def _issues_of(issues, kind: str) -> list[str]:
    return [msg for k, _, msg in issues if k == kind]


def test_page_schema_and_staleness(tmp_path):
    _concept(tmp_path, "chu-xu", "储蓄", updated="2026-01-01")  # stale (>90d before mid-July)
    path = tmp_path / "wiki" / "concepts" / "po-sun.md"
    _write(path, {"type": "concept", "title": "破损页", "slug": "po-sun"}, "# 破损页\n\n" + "长内容" * 40 + "\n")
    _index(tmp_path, ["- [[chu-xu|储蓄]] — s · 2026-01-01", "- [[po-sun|破损页]] — s · 2026-01-01"])

    _, issues = collect_issues(tmp_path)
    assert any("missing confidence" in msg for msg in _issues_of(issues, "page-schema"))
    assert any("not updated since 2026-01-01" in msg for msg in _issues_of(issues, "staleness"))


def test_coverage_gap_requires_two_sources(tmp_path):
    candidate = {
        "id": "s:C1",
        "kind": "concept",
        "name": "现代货币理论",
        "evidence": ["E1"],
        "proposed_action": "create_concept",
    }
    for slug in ("source-a", "source-b"):
        _write(
            tmp_path / "wiki" / "sources" / f"{slug}.md",
            {
                "type": "source",
                "title": slug,
                "slug": slug,
                "platform": "web",
                "source_url": "https://e.com",
                "raw_path": "raw/x",
                "raw_sha256": "h",
                "collected_at": "2026-07-14T00:00:00+00:00",
                "digest_candidates": [dict(candidate, id=f"{slug}:C1")],
            },
            "# S\n\n" + "正文" * 60 + "\n",
        )
    (tmp_path / "raw" / "x").mkdir(parents=True)
    _index(tmp_path, [])

    _, issues = collect_issues(tmp_path)
    gaps = _issues_of(issues, "coverage-gap")
    assert len(gaps) == 1 and "xian-dai-huo-bi-li-lun" in gaps[0] and "2 sources" in gaps[0]


def test_index_drift_and_orphan(tmp_path):
    _concept(tmp_path, "chu-xu", "储蓄")
    _concept(tmp_path, "gu-er", "孤儿概念")
    # chu-xu is indexed and linked from a synthesis page; gu-er is neither
    _index(tmp_path, ["- [[chu-xu|储蓄]] — s · 2026-07-14"])
    _write(
        tmp_path / "wiki" / "synthesis" / "note.md",
        {"type": "synthesis", "title": "n", "slug": "note"},
        "# n\n\n见 [[chu-xu|储蓄]]。" + "填充" * 40 + "\n",
    )

    _, issues = collect_issues(tmp_path)
    drift = _issues_of(issues, "index-drift")
    orphan = _issues_of(issues, "orphan")
    assert len(drift) == 1 and "gu-er" in drift[0]
    assert len(orphan) == 1 and "no inbound" in orphan[0]


def test_duplicates_flagged_only_within_domain(tmp_path):
    _concept(tmp_path, "chen-mo-cheng-ben", "沉没成本", domain="finance")
    _concept(tmp_path, "chen-mo-cheng-ben-hun-lian", "沉没成本", domain="relationship")
    _concept(tmp_path, "chu-xu", "储蓄", domain="finance")
    _concept(tmp_path, "chu-xu-zuo-yong", "储蓄的作用", domain="finance")
    _index(
        tmp_path,
        [
            "- [[chen-mo-cheng-ben|沉没成本]] — s · 2026-07-14",
            "- [[chen-mo-cheng-ben-hun-lian|沉没成本]] — s · 2026-07-14",
            "- [[chu-xu|储蓄]] — s · 2026-07-14",
            "- [[chu-xu-zuo-yong|储蓄的作用]] — s · 2026-07-14",
        ],
    )
    _, issues = collect_issues(tmp_path)
    duplicates = _issues_of(issues, "duplicate")
    # same-domain near-dup flagged once; cross-domain same title is by design
    assert len(duplicates) == 1
    assert "chu-xu" in duplicates[0]


def test_maybe_autolint_counts_ingests_since_last_lint(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "lint_every_n_ingests", 2)
    log = tmp_path / "wiki" / "log.md"
    log.parent.mkdir(parents=True)
    stamp = "2026-07-14 10:00:00"
    log.write_text(
        "---\ntype: system-log\n---\n# Log\n"
        f"\n{stamp} | ingest | a | synced | m\n",
        encoding="utf-8",
    )
    assert maybe_autolint(tmp_path) is None  # 1 < 2
    log.open("a", encoding="utf-8").write(f"\n{stamp} | ingest | b | synced | m\n")
    report = maybe_autolint(tmp_path)
    assert report is not None and report.exists()
    # the lint log entry resets the counter
    assert maybe_autolint(tmp_path) is None
    monkeypatch.setattr(settings, "lint_every_n_ingests", 0)
    assert maybe_autolint(tmp_path) is None


# ---------------------------------------------------------------- P-D3.4


class FakeLinker:
    model = "fake-linker"
    attempts = 3

    def __init__(self, alignments_by_title: dict[str, LinkAlignment]) -> None:
        self.alignments_by_title = alignments_by_title
        self.calls = 0

    def configured(self) -> bool:
        return True

    async def link(self, mentions, namespace, *, cross_domain=None, classify_domain=False, skill_text=None):
        self.calls += 1
        return LinkResult(
            alignments={
                mention.name: self.alignments_by_title[mention.name]
                for mention in mentions
                if mention.name in self.alignments_by_title
            }
        )


def test_merge_plan_reports_cross_language_pairs_plan_only(tmp_path):
    _concept(tmp_path, "austrian-economics", "Austrian economics", domain="finance")
    _concept(tmp_path, "ao-di-li-jing-ji-xue-pai", "奥地利经济学派", domain="finance")
    _concept(tmp_path, "chu-xu", "储蓄", domain="finance")
    _index(tmp_path, [])
    before = {
        path.as_posix(): path.read_text(encoding="utf-8")
        for path in sorted((tmp_path / "wiki").rglob("*.md"))
    }
    # only latin-titled pages are queried (structural self-exclusion); a hit
    # into the Chinese-titled namespace is a cross-language pair
    linker = FakeLinker(
        {
            "Austrian economics": LinkAlignment(
                mention="Austrian economics", decision="existing", slug="ao-di-li-jing-ji-xue-pai"
            ),
        }
    )

    summary = run_merge_plan(tmp_path, linker=linker)

    assert linker.calls == 1
    pair_sets = [frozenset((pair["a"], pair["b"])) for pair in summary["pairs"] if pair["reason"] == "semantic-link"]
    assert pair_sets == [frozenset(("ao-di-li-jing-ji-xue-pai", "austrian-economics"))]
    report = Path(summary["report"]).read_text(encoding="utf-8")
    assert "plan-only" in report and "austrian-economics" in report
    # plan-only: nothing in the wiki changed
    after = {
        path.as_posix(): path.read_text(encoding="utf-8")
        for path in sorted((tmp_path / "wiki").rglob("*.md"))
    }
    assert before == after
