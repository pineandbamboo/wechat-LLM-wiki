import yaml

from app.digest.input import build_digest_input_from_markdown, parse_markdown_document


def test_parse_markdown_frontmatter_and_sections():
    doc = parse_markdown_document(
        """---
type: source
title: Example
tags: [source]
---
# Example

## Summary

Old AI summary.

## Extracted Content

### Part A

First claim.

Second claim.

## Related Questions

- Old question
"""
    )

    assert doc.frontmatter["type"] == "source"
    assert doc.title == "Example"
    assert [section.heading for section in doc.sections] == [
        "Summary",
        "Extracted Content",
        "Part A",
        "Related Questions",
    ]


def test_digest_input_uses_source_content_sections_and_evidence_anchors():
    digest_input = build_digest_input_from_markdown(
        """---
type: source
title: Digest Me
platform: web
content_sha256: old-hash
---
# Digest Me

## Summary

Old generated summary that should not be redigested.

## Extracted Content

The first evidence paragraph has useful source material.

The second evidence paragraph has another claim.

## Transcript

Transcript evidence is source-like too.

## Key Points

- Old generated point.
""",
        source_path="knowledge-base/wiki/sources/digest-me.md",
    )

    assert digest_input.title == "Digest Me"
    assert digest_input.source_type == "source"
    assert digest_input.content_sha256 != "old-hash"
    assert "Old generated summary" not in digest_input.content
    assert "Old generated point" not in digest_input.content
    assert "Transcript evidence" in digest_input.content
    assert [anchor.id for anchor in digest_input.evidence_anchors] == ["E1", "E2", "E3"]
    assert digest_input.evidence_anchors[0].section == "Extracted Content"


def test_digest_input_marks_personal_writing_from_frontmatter():
    digest_input = build_digest_input_from_markdown(
        """---
type: personal-writing
title: My Position
---
# My Position

I think this idea needs a narrower boundary.
""",
        source_path="notes/my-position.md",
    )

    assert digest_input.source_type == "personal-writing"
    assert digest_input.is_personal_writing is True
    assert yaml.safe_load(digest_input.frontmatter_yaml)["type"] == "personal-writing"
