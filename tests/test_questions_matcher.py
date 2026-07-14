from __future__ import annotations

from pathlib import Path

import yaml

from app.wiki.questions import QuestionMatcher
from scripts.wiki_lint import collect_issues


def _write_markdown(path: Path, frontmatter: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n"
        + body,
        encoding="utf-8",
    )


def _frontmatter(path: Path) -> dict:
    _, fm_text, _ = path.read_text(encoding="utf-8").split("---", 2)
    return yaml.safe_load(fm_text)


def test_question_matcher_writes_source_matches_and_section(tmp_path):
    root = tmp_path / "knowledge-base"
    raw = root / "raw" / "web" / "pkg"
    raw.mkdir(parents=True)
    (root / "wiki" / "QUESTIONS.md").parent.mkdir(parents=True)
    (root / "wiki" / "QUESTIONS.md").write_text(
        """---
type: system-questions
graph-excluded: true
---
# Questions

## Open Questions

- How do digest candidates preserve source evidence?
- What is unrelated billing behavior?

## Resolved Questions
""",
        encoding="utf-8",
    )
    source = root / "wiki" / "sources" / "digest-source.md"
    _write_markdown(
        source,
        {
            "type": "source",
            "title": "Digest Source",
            "slug": "digest-source",
            "platform": "web",
            "source_url": "https://example.com/digest",
            "raw_path": raw.as_posix(),
            "raw_sha256": "rawhash",
            "collected_at": "2026-07-03T00:00:00+00:00",
        },
        """# Digest Source

## Summary

Digest candidates preserve source evidence and review status.

## Extracted Content

Structured candidates preserve source evidence before safe-create.
""",
    )

    result = QuestionMatcher(root=root).check_source(source, write=True)

    assert [match.question for match in result.matches] == [
        "How do digest candidates preserve source evidence?"
    ]
    fm = _frontmatter(source)
    assert fm["questions_checked_at"]
    assert fm["question_matches"] == [
        {
            "id": "how-do-digest-candidates-preserve-source-evidence",
            "question": "How do digest candidates preserve source evidence?",
            "matched_terms": ["candidates", "digest", "evidence", "preserve", "source"],
            "score": 5,
            "status": "candidate",
        }
    ]
    text = source.read_text(encoding="utf-8")
    assert "## Related Open Questions" in text
    assert "- `how-do-digest-candidates-preserve-source-evidence` How do digest candidates preserve source evidence?" in text

    _, issues = collect_issues(root)
    assert issues == []


def test_question_matcher_records_empty_check_when_no_open_questions(tmp_path):
    root = tmp_path / "knowledge-base"
    raw = root / "raw" / "web" / "pkg"
    raw.mkdir(parents=True)
    (root / "wiki" / "QUESTIONS.md").parent.mkdir(parents=True)
    (root / "wiki" / "QUESTIONS.md").write_text(
        "---\ntype: system-questions\ngraph-excluded: true\n---\n# Questions\n\n## Open Questions\n\n## Resolved Questions\n",
        encoding="utf-8",
    )
    source = root / "wiki" / "sources" / "source.md"
    _write_markdown(
        source,
        {
            "type": "source",
            "title": "Source",
            "slug": "source",
            "platform": "web",
            "source_url": "https://example.com/source",
            "raw_path": raw.as_posix(),
            "raw_sha256": "rawhash",
            "collected_at": "2026-07-03T00:00:00+00:00",
        },
        "# Source\n\n## Summary\n\nThis body is long enough for lint and has no question matches.",
    )

    result = QuestionMatcher(root=root).check_source(source, write=True)

    assert result.matches == []
    fm = _frontmatter(source)
    assert fm["questions_checked_at"]
    assert fm["question_matches"] == []
    assert "## Related Open Questions" not in source.read_text(encoding="utf-8")
