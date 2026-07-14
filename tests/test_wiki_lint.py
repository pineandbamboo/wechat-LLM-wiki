from scripts.wiki_lint import collect_issues


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_wiki_lint_ignores_template_source_schema(tmp_path):
    root = tmp_path / "knowledge-base"
    _write(
        root / "wiki" / "templates" / "source-template.md",
        "---\ntype: source\n---\n# Source Template\n",
    )

    _, issues = collect_issues(root)

    assert issues == []


def test_wiki_lint_ignores_wikilinks_inside_source_extracted_content(tmp_path):
    root = tmp_path / "knowledge-base"
    raw = root / "raw" / "pdf" / "pkg"
    raw.mkdir(parents=True)
    _write(
        root / "wiki" / "sources" / "source.md",
        f"""---
type: source
source_url: file:///tmp/source.pdf
raw_path: {raw.as_posix()}
raw_sha256: abc
platform: pdf
collected_at: 2026-07-01T00:00:00Z
---
# Source

## Extracted Content

Original text mentions [[missing-source-link]] and should not become a wiki lint issue.

## Original Document Heading

More extracted text mentions [[another-missing-source-link]] after a source-owned heading.

## Limitations

- None.
""",
    )

    _, issues = collect_issues(root)

    assert issues == []


def test_wiki_lint_still_flags_broken_wikilinks_outside_extracted_content(tmp_path):
    root = tmp_path / "knowledge-base"
    _write(
        root / "wiki" / "concepts" / "concept.md",
        "---\ntype: concept\n---\n# Concept\n\n"
        "This concept page has enough explanatory body text to avoid being reported as a stub. "
        "It still references [[missing-concept]] outside extracted source content.\n",
    )

    _, issues = collect_issues(root)

    # P-D3.5 adds page-schema/orphan checks that also fire on this minimal
    # fixture; this test only pins the broken-wikilink behavior.
    assert (
        "broken-wikilink",
        root / "wiki" / "concepts" / "concept.md",
        "missing target [[missing-concept]]",
    ) in issues
