from __future__ import annotations

import yaml

from app.wiki.query import WikiQueryHelper


def _write_markdown(path, frontmatter: dict, body: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n"
        + body,
        encoding="utf-8",
    )


def test_wiki_query_helper_persists_source_grounded_answer_and_log(tmp_path):
    root = tmp_path / "knowledge-base"
    raw = root / "raw" / "web" / "pkg"
    raw.mkdir(parents=True)
    _write_markdown(
        root / "wiki" / "sources" / "digest-source.md",
        {
            "type": "source",
            "title": "Digest Source",
            "slug": "digest-source",
            "platform": "web",
            "source_url": "https://example.com/digest",
            "raw_path": raw.as_posix(),
            "raw_sha256": "rawhash",
            "collected_at": "2026-07-03T00:00:00+00:00",
            "confidence": "low",
        },
        """# Digest Source

## Summary

Digest candidates should stay reviewable before becoming durable wiki pages.

## Key Points

- Structured candidates preserve source evidence and review status. (evidence: E1)

## Evidence

- E1 [Extracted Content] Structured candidates preserve source evidence and review status.

## Confidence Notes

- Single source, low confidence until reviewed.
""",
    )
    _write_markdown(
        root / "wiki" / "concepts" / "digest-candidates.md",
        {
            "type": "concept",
            "title": "Digest Candidates",
            "slug": "digest-candidates",
            "aliases": ["Structured Candidates"],
            "supporting_sources": [{"source_slug": "digest-source", "evidence": ["E1"]}],
        },
        "# Digest Candidates\n\nConcept context that should not replace source evidence.",
    )
    (root / "wiki" / "index.md").parent.mkdir(parents=True, exist_ok=True)
    (root / "wiki" / "index.md").write_text(
        """---
type: system-index
graph-excluded: true
---
# Index

## Recent Sources

- [[digest-source|Digest Source]]

## Key Concepts

- [[digest-candidates|Digest Candidates]]
""",
        encoding="utf-8",
    )

    result = WikiQueryHelper(root=root).answer("How do digest candidates preserve evidence?")

    assert result.output_path.exists()
    report = result.output_path.read_text(encoding="utf-8")
    assert "## Answer" in report
    assert "[[digest-source|Digest Source]]" in report
    assert "Structured candidates preserve source evidence and review status." in report
    assert "## Confidence Notes" in report
    assert "Single source" in report
    assert result.source_slugs == ["digest-source"]
    log = (root / "wiki" / "log.md").read_text(encoding="utf-8")
    assert " | query | system | completed | " in log
    assert result.output_path.as_posix() in log
