from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

from scripts.wiki_repair import run_repair


def _write_markdown(path, frontmatter: dict, body: str = ""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body,
        encoding="utf-8",
    )


def _read_fm_body(path: Path):
    text = path.read_text(encoding="utf-8")
    _, fm_text, body = text.split("---", 2)
    return yaml.safe_load(fm_text) or {}, body


def _raw_fingerprint(root: Path) -> str:
    """Content+path hash of everything under raw/, used to prove the Raw
    layer is never touched by repair (dry-run or real)."""
    hasher = hashlib.sha256()
    raw_dir = root / "raw"
    if raw_dir.exists():
        for path in sorted(raw_dir.rglob("*")):
            if path.is_file():
                hasher.update(path.relative_to(raw_dir).as_posix().encode("utf-8"))
                hasher.update(path.read_bytes())
    return hasher.hexdigest()


def _seed_kb(root: Path) -> None:
    """One existing concept page (source_count=1, from source-a) plus a
    second source page whose candidate exactly matches it by title -- a
    genuine update_concept opportunity for repair to pick up."""
    raw_a = root / "raw" / "web" / "source-a"
    raw_a.mkdir(parents=True, exist_ok=True)
    (raw_a / "metadata.json").write_text('{"platform": "web"}', encoding="utf-8")

    _write_markdown(
        root / "wiki" / "concepts" / "chu-xu.md",
        {
            "type": "concept",
            "title": "储蓄",
            "slug": "chu-xu",
            "aliases": [],
            "date": "2026-01-01",
            "updated": "2026-01-01",
            "source_count": 1,
            "confidence": "low",
            "tags": ["concept"],
            "generated_by": "llm",
            "review_status": "candidate",
            "supporting_sources": [{"source_slug": "source-a", "candidate_id": "source-a:C1", "evidence": ["E1"]}],
        },
        "# 储蓄\n\n## Definition\n\n储蓄描述。\n\n## Source Evidence\n\n"
        "- Source: [[source-a|Source A]]\n- Candidate: `source-a:C1`\n- Evidence anchors: E1\n\n"
        "## Review Notes\n\nThis page was created by the P2.1 safe-create workflow.\n",
    )

    raw_b = root / "raw" / "web" / "source-b"
    raw_b.mkdir(parents=True, exist_ok=True)
    (raw_b / "metadata.json").write_text('{"platform": "web"}', encoding="utf-8")

    _write_markdown(
        root / "wiki" / "sources" / "source-b.md",
        {
            "type": "source",
            "title": "Source B",
            "slug": "source-b",
            "platform": "web",
            "source_url": "https://example.com/source-b",
            "canonical_source": "https://example.com/source-b",
            "collected_at": "2026-07-10T00:00:00+00:00",
            "raw_path": raw_b.as_posix(),
            "raw_sha256": "rawhash-b",
            "content_sha256": "source-b-content-hash",
            "digest_content_sha256": "source-b-digest-hash",
            "digest_candidates": [
                {
                    "id": "source-b:C9",
                    "kind": "concept",
                    "name": "储蓄",
                    "description": "储蓄是资本形成的前提。",
                    "evidence": ["E5", "E6"],
                    "confidence": "low",
                    "matched_slug": "this-value-must-be-ignored-by-repair",
                    "proposed_action": "create_concept",
                    "review_status": "candidate",
                    "generated_by": "llm",
                    "model": "test",
                    "content_sha256": "source-b-digest-hash",
                    "external_fact_support": True,
                }
            ],
        },
        "# Source B\n\n## Summary\n\nSource B summary body.\n",
    )


def test_dry_run_writes_nothing_and_reports_would_update(tmp_path):
    root = tmp_path / "knowledge-base"
    _seed_kb(root)
    concept_path = root / "wiki" / "concepts" / "chu-xu.md"
    before_concept = concept_path.read_text(encoding="utf-8")
    before_raw = _raw_fingerprint(root)
    log_path = root / "wiki" / "log.md"
    log_existed_before = log_path.exists()

    summary = run_repair(root, dry_run=True)

    assert summary["dry_run"] is True
    assert summary["sources_scanned"] == 1
    assert summary["updates_applied"] == 1
    assert summary["updates_skipped"] == 0

    # Nothing was written: concept page, raw/, and log.md are all untouched.
    assert concept_path.read_text(encoding="utf-8") == before_concept
    assert _raw_fingerprint(root) == before_raw
    assert log_path.exists() == log_existed_before


def test_real_run_applies_then_second_run_is_fully_idempotent(tmp_path):
    root = tmp_path / "knowledge-base"
    _seed_kb(root)
    before_raw = _raw_fingerprint(root)

    first = run_repair(root, dry_run=False)
    assert first["dry_run"] is False
    assert first["sources_scanned"] == 1
    assert first["updates_applied"] == 1
    assert first["updates_skipped"] == 0

    concept_path = root / "wiki" / "concepts" / "chu-xu.md"
    fm, body = _read_fm_body(concept_path)
    assert fm["source_count"] == 2
    assert len(fm["supporting_sources"]) == 2
    assert "source-b:C9" in body
    after_first_text = concept_path.read_text(encoding="utf-8")

    log_text_after_first = (root / "wiki" / "log.md").read_text(encoding="utf-8")
    assert "repair" in log_text_after_first

    second = run_repair(root, dry_run=False)
    assert second["updates_applied"] == 0
    assert second["updates_skipped"] == 1
    assert second["skip_reasons_by_type"].get("already_applied") == 1

    # Full idempotency: concept page, log.md, and raw/ are all unchanged
    # between the first and second real runs.
    assert concept_path.read_text(encoding="utf-8") == after_first_text
    assert (root / "wiki" / "log.md").read_text(encoding="utf-8") == log_text_after_first
    assert _raw_fingerprint(root) == before_raw


def test_repair_ignores_create_actions_and_reports_them_separately(tmp_path):
    """A source whose candidate has no existing page match must be left
    alone by repair (create_concept is out of scope for this script)."""
    root = tmp_path / "knowledge-base"
    _seed_kb(root)
    _write_markdown(
        root / "wiki" / "sources" / "source-c.md",
        {
            "type": "source",
            "title": "Source C",
            "slug": "source-c",
            "platform": "web",
            "source_url": "https://example.com/source-c",
            "canonical_source": "https://example.com/source-c",
            "collected_at": "2026-07-11T00:00:00+00:00",
            "raw_path": (root / "raw" / "web" / "source-c").as_posix(),
            "raw_sha256": "rawhash-c",
            "content_sha256": "source-c-content-hash",
            "digest_content_sha256": "source-c-digest-hash",
            "digest_candidates": [
                {
                    "id": "source-c:C1",
                    "kind": "concept",
                    "name": "全新概念不曾出现过",
                    "description": "一个全新的概念。",
                    "evidence": ["E1"],
                    "confidence": "low",
                    "matched_slug": None,
                    "proposed_action": "create_concept",
                    "review_status": "candidate",
                    "generated_by": "llm",
                    "model": "test",
                    "content_sha256": "source-c-digest-hash",
                    "external_fact_support": True,
                }
            ],
        },
        "# Source C\n\n## Summary\n\nSource C summary body.\n",
    )

    summary = run_repair(root, dry_run=False)
    by_source = {report["source_slug"]: report for report in summary["reports"]}
    assert by_source["source-c"]["update_candidates"] == 0
    assert by_source["source-c"]["non_update_actions"] == {"create_concept": 1}
    assert not (root / "wiki" / "concepts" / "quan-xin-gai-nian-bu-ceng-chu-xian-guo.md").exists()
