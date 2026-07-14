"""P-D3.1 存量归域（--assign-domains）与 Stage B 重放（--relink）。

Fake linker only — the live model is exercised by the opt-in probe script.
Raw immutability is asserted with a content fingerprint, mirroring
tests/test_wiki_repair.py.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from app.core.config import settings
from app.digest.linker import LinkAlignment, LinkResult
from scripts.wiki_repair import run_assign_domains, run_relink


@pytest.fixture(autouse=True)
def _pinned_domain_vocabulary(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "finance:金融投资,relationship:婚恋,tech:技术")


def _write_markdown(path: Path, frontmatter: dict, body: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body,
        encoding="utf-8",
    )


def _read_fm(path: Path) -> dict:
    _, fm_text, _ = path.read_text(encoding="utf-8").split("---", 2)
    return yaml.safe_load(fm_text) or {}


def _raw_fingerprint(root: Path) -> str:
    hasher = hashlib.sha256()
    raw_dir = root / "raw"
    if raw_dir.exists():
        for path in sorted(raw_dir.rglob("*")):
            if path.is_file():
                hasher.update(path.relative_to(raw_dir).as_posix().encode("utf-8"))
                hasher.update(path.read_bytes())
    return hasher.hexdigest()


class FakeLinker:
    model = "fake-linker"
    attempts = 3

    def __init__(self, *, classifications: dict | None = None, link_result: LinkResult | None = None) -> None:
        self.classifications = classifications or {}
        self.link_result = link_result
        self.link_calls = 0

    def configured(self) -> bool:
        return True

    async def classify_domains(self, items, domains=None):
        return {item["id"]: self.classifications[item["id"]] for item in items if item["id"] in self.classifications}

    async def link(self, mentions, namespace, *, cross_domain=None, classify_domain=False, skill_text=None):
        self.link_calls += 1
        return self.link_result


def _seed_kb(root: Path) -> None:
    (root / "raw" / "web" / "pkg").mkdir(parents=True)
    (root / "raw" / "web" / "pkg" / "metadata.json").write_text('{"platform": "web"}', encoding="utf-8")
    _write_markdown(
        root / "wiki" / "sources" / "source-a.md",
        {"type": "source", "title": "小岛经济学", "slug": "source-a", "platform": "web"},
        "# 小岛经济学\n\n## Summary\n\n一本讲经济学的书。\n",
    )
    _write_markdown(
        root / "wiki" / "sources" / "source-b.md",
        {"type": "source", "title": "杂记", "slug": "source-b", "platform": "web"},
        "# 杂记\n\n## Summary\n\n主题模糊的收藏。\n",
    )
    # propagated: supported by source-a only
    _write_markdown(
        root / "wiki" / "concepts" / "chu-xu.md",
        {
            "type": "concept",
            "title": "储蓄",
            "slug": "chu-xu",
            "supporting_sources": [{"source_slug": "source-a", "candidate_id": "source-a:C1", "evidence": ["E1"]}],
        },
        "# 储蓄\n\n## Definition\n\n储蓄是延迟消费。\n",
    )
    # no supporting sources -> direct LLM classification
    _write_markdown(
        root / "wiki" / "concepts" / "transformer.md",
        {"type": "concept", "title": "Transformer", "slug": "transformer", "supporting_sources": []},
        "# Transformer\n\n## Definition\n\n一种神经网络架构。\n",
    )
    _write_markdown(
        root / "wiki" / "index.md",
        {"type": "system-index"},
        "# Index\n\n## Recent Sources\n\n## Key Concepts\n\n"
        "- [[chu-xu|储蓄]] — 储蓄是延迟消费。 · 2026-07-01\n"
        "- [[transformer|Transformer]] — 一种神经网络架构。 · 2026-07-01\n\n"
        "## Key Entities\n",
    )


def test_assign_domains_propagates_classifies_moves_and_reports(tmp_path):
    _seed_kb(tmp_path)
    raw_before = _raw_fingerprint(tmp_path)
    linker = FakeLinker(
        classifications={
            "source-a": ("finance", "high"),
            "source-b": ("finance", "low"),  # low confidence -> inbox
            "transformer": ("tech", "high"),
        }
    )

    summary = run_assign_domains(tmp_path, linker=linker)

    assert _raw_fingerprint(tmp_path) == raw_before
    # sources: classified in place, files stay flat
    assert _read_fm(tmp_path / "wiki" / "sources" / "source-a.md")["domain"] == "finance"
    assert _read_fm(tmp_path / "wiki" / "sources" / "source-b.md")["domain"] == "inbox"
    # pages: propagated vs directly classified, moved into domain dirs
    chu_xu = tmp_path / "wiki" / "concepts" / "finance" / "chu-xu.md"
    transformer = tmp_path / "wiki" / "concepts" / "tech" / "transformer.md"
    assert chu_xu.exists() and _read_fm(chu_xu)["domain"] == "finance"
    assert transformer.exists() and _read_fm(transformer)["domain"] == "tech"
    assert not (tmp_path / "wiki" / "concepts" / "chu-xu.md").exists()
    methods = {row["slug"]: row["method"] for row in summary["pages"]}
    assert methods["chu-xu"] == "propagated"
    assert methods["transformer"] == "llm:high"
    # index regrouped into per-domain sections, summaries kept
    index_text = (tmp_path / "wiki" / "index.md").read_text(encoding="utf-8")
    assert "## Key Concepts · finance" in index_text
    assert "## Key Concepts · tech" in index_text
    assert "储蓄是延迟消费。" in index_text
    # human-review report persisted under outputs/
    report = Path(summary["report"])
    assert report.exists()
    report_text = report.read_text(encoding="utf-8")
    assert "| chu-xu | concepts | finance | propagated |" in report_text
    assert "| source-b | inbox | low | llm |" in report_text


def test_assign_domains_is_idempotent(tmp_path):
    _seed_kb(tmp_path)
    linker = FakeLinker(
        classifications={
            "source-a": ("finance", "high"),
            "source-b": ("finance", "high"),
            "transformer": ("tech", "high"),
        }
    )
    run_assign_domains(tmp_path, linker=linker)
    second = run_assign_domains(tmp_path, linker=FakeLinker())  # no classifications needed

    assert second["pages_moved"] == 0
    assert all(row["method"] == "already-set" for row in second["pages"])


def test_assign_domains_dry_run_writes_nothing(tmp_path):
    _seed_kb(tmp_path)
    before = {
        path.as_posix(): path.read_text(encoding="utf-8")
        for path in sorted((tmp_path / "wiki").rglob("*.md"))
    }
    linker = FakeLinker(
        classifications={
            "source-a": ("finance", "high"),
            "source-b": ("finance", "high"),
            "transformer": ("tech", "high"),
        }
    )

    summary = run_assign_domains(tmp_path, dry_run=True, linker=linker)

    after = {
        path.as_posix(): path.read_text(encoding="utf-8")
        for path in sorted((tmp_path / "wiki").rglob("*.md"))
    }
    assert before == after
    assert summary["report"] is None
    assert not (tmp_path / "outputs").exists()
    assert {row["slug"]: row["domain"] for row in summary["pages"]} == {
        "chu-xu": "finance",
        "transformer": "tech",
    }


def _seed_relink_source(root: Path) -> Path:
    _write_markdown(
        root / "wiki" / "concepts" / "austrian-economics.md",
        {"type": "concept", "title": "Austrian economics", "slug": "austrian-economics"},
        "# Austrian economics\n\n## Definition\n\n经济学流派。\n",
    )
    source = root / "wiki" / "sources" / "source-a.md"
    _write_markdown(
        source,
        {
            "type": "source",
            "title": "Source A",
            "slug": "source-a",
            "platform": "web",
            "content_sha256": "sha",
            "digest_candidates": [
                {
                    "id": "source-a:C1",
                    "kind": "concept",
                    "name": "奥地利经济学派",
                    "description": "经济学流派。",
                    "evidence": ["E1"],
                    "confidence": "low",
                    "matched_slug": None,
                    "proposed_action": "create_concept",
                    "review_status": "candidate",
                    "generated_by": "llm",
                    "model": "test",
                    "content_sha256": "sha",
                    "external_fact_support": True,
                }
            ],
        },
        "# Source A\n",
    )
    return source


def test_relink_refines_candidates_and_records_digest_link(tmp_path):
    source = _seed_relink_source(tmp_path)
    linker = FakeLinker(
        link_result=LinkResult(
            alignments={
                "奥地利经济学派": LinkAlignment(
                    mention="奥地利经济学派", decision="existing", slug="austrian-economics"
                )
            },
            source_domain="finance",
        )
    )

    summary = run_relink(tmp_path, linker=linker)

    assert summary["sources_relinked"] == 1
    assert summary["candidates_changed"] == 1
    fm = _read_fm(source)
    assert fm["digest_candidates"][0]["matched_slug"] == "austrian-economics"
    assert fm["digest_candidates"][0]["proposed_action"] == "update_concept"
    assert fm["digest_link"]["alignments"]["source-a:C1"]["decision"] == "existing"
    assert fm["domain"] == "finance"


def test_relink_link_failure_keeps_source_untouched(tmp_path):
    source = _seed_relink_source(tmp_path)
    before = source.read_text(encoding="utf-8")

    summary = run_relink(tmp_path, linker=FakeLinker(link_result=None))

    assert summary["sources_relinked"] == 0
    assert summary["sources_failed"] == 1
    assert source.read_text(encoding="utf-8") == before


def test_relink_dry_run_reports_without_writing(tmp_path):
    source = _seed_relink_source(tmp_path)
    before = source.read_text(encoding="utf-8")
    linker = FakeLinker(
        link_result=LinkResult(
            alignments={
                "奥地利经济学派": LinkAlignment(
                    mention="奥地利经济学派", decision="existing", slug="austrian-economics"
                )
            }
        )
    )

    summary = run_relink(tmp_path, dry_run=True, linker=linker)

    assert summary["sources_relinked"] == 1
    assert summary["candidates_changed"] == 1
    assert source.read_text(encoding="utf-8") == before
