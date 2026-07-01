---
type: review-report
generated_by: llm
created_at: 2026-07-01
topic: External PDF URL smoke review
confidence: high
sources:
  - https://s29.q4cdn.com/175625835/files/doc_downloads/test.pdf
  - knowledge-base/wiki/sources/test.md
---

# External PDF URL Smoke Review

## Scope

User-provided URL:

`https://s29.q4cdn.com/175625835/files/doc_downloads/test.pdf`

WeKnora was intentionally ignored; local wiki ingest and verification were the target.

## Result

- Item: `7a2abb02-cf29-4edb-a6aa-44f7765df0b7`
- Status: `synced`
- Platform / media type: `pdf` / `pdf`
- WeKnora sync status: `skipped`
- Source page: `knowledge-base/wiki/sources/test.md`
- RawPackage: `knowledge-base/raw/pdf/20260701-065411-pdf-https-s29-q4cdn-com-175625835-files-7a2abb02`

## Evidence

- HTTP response `content-type`: `application/pdf`
- HTTP response `content-length`: `3908`
- Archived file size: `3908` bytes
- Extracted text:

```text
This is a test PDF document.
If you can read this, you have Adobe Acrobat Reader installed on your computer.
```

- Converter warnings: none recorded.
- `wiki_lint`: `Issues: 0`
- Full test suite: `48 passed, 1 skipped`

## Adversarial Notes

No blocking issue was found for this URL.

Checks performed:

- URL was classified as `pdf`, not generic `web`.
- The project HTTP downloader fetched and archived the PDF before conversion.
- `response_headers.json` was persisted.
- `source_url` and `canonical_source` remained the original external URL.
- RawPackage SHA and content hash were populated.
- Source page frontmatter passed lint.

Remaining risk:

- This is a very small text-only PDF, so it does not stress layout-heavy, scanned, encrypted, or image-only PDFs.
