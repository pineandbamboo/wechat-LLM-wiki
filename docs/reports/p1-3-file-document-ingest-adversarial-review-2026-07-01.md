---
type: review-report
generated_by: llm
created_at: 2026-07-01
topic: P1.3 file/document ingest adversarial review
confidence: medium
sources:
  - backend/app/ingest/processor.py
  - backend/app/adapters/document.py
  - backend/app/services/markitdown_converter.py
  - tests/integration/test_document_real_pdf_ingest.py
  - knowledge-base/wiki/sources/llm-wiki-da-jian-jiao-cheng-fei-shu-yun-wen-dang.md
---

# P1.3 File / Document Ingest Adversarial Review

## Scope

Review target: P1.3 local PDF and PDF URL ingest path using MarkItDown.

Real test artifact:

- Input: `/Users/yuxiang/Downloads/LLM Wiki 搭建教程 - 飞书云文档.pdf`
- Size: 2.5 MB
- Result item: `99fadf4d-ec32-44bc-bea4-a18a71bdc305`
- Source page: `knowledge-base/wiki/sources/llm-wiki-da-jian-jiao-cheng-fei-shu-yun-wen-dang.md`

## Test Evidence

- Real PDF ingest completed with `status: synced`.
- Parsed platform/media type: `pdf` / `pdf`.
- WeKnora sync was `skipped` because WeKnora is not configured.
- Extracted content length: 33,438 bytes in RawPackage `content.md`.
- Source page length: 36,094 bytes.
- Full test suite after review: `45 passed, 1 skipped`.

## Findings

### Fixed: converter warnings were not structured

During real PDF ingest, pdfminer emitted repeated `FontBBox` warnings to stderr. Before the review fix, these warnings did not enter `ParsedItem.warnings`, RawPackage metadata, or source-page `Limitations`.

Fix applied:

- `MarkItDownConverter` now captures converter stderr.
- Warnings are deduplicated and capped.
- Future source pages can surface converter warnings as `parsing_status: partial`.
- The real Feishu PDF source page was updated to record the observed FontBBox warning in `Limitations`.

### Remaining risk: PDF text extraction is not semantic parsing

The Feishu PDF text was extractable, but comments, side notes, line breaks, code block numbering, and page/sidebar artifacts are interleaved into the body text. This is acceptable for P1.3 raw source capture, but not enough for high-quality concept extraction.

Recommended next hardening:

- Add document-specific cleanup/normalization rules after MarkItDown.
- Preserve page boundaries when available.
- Add source-page notes for extracted comments or sidebars when the converter cannot distinguish them.

### Remaining risk: non-PDF document formats are classified but not real-sample verified

DOCX/PPTX/XLSX/EPub/CSV/JSON/XML/ZIP route to the document path, but only PDF has a real integration smoke test.

Recommended next hardening:

- Add one real fixture each for DOCX and PPTX.
- Keep large binary fixtures out of git; generate minimal fixtures in tests where practical.

### Remaining risk: local-file provenance is local-path based

For local uploads, `source_url` and `canonical_source` point to the archived RawPackage file URI. RawPackage metadata retains the original local `payload_path` and filename. This is reasonable for local file ingest, but downstream source pages may benefit from explicit `original_file_name` in frontmatter.

Recommended next hardening:

- Add `original_file_name` and `source_kind` to source-page frontmatter for file ingests.

### Remaining risk: live PDF URL and WeKnora sync were not externally verified

PDF URL behavior is covered through tests and the controlled downloader path, but no external live PDF URL was submitted in this review. WeKnora remained skipped because credentials are not configured.

Recommended next hardening:

- Test one user-approved public PDF URL.
- Test WeKnora sync after configuring `WEKNORA_BASE_URL`, `WEKNORA_API_KEY`, and `WEKNORA_KNOWLEDGE_BASE_ID`.

## Confidence Notes

Confidence is medium:

- High confidence in local PDF ingest because it was tested with a real user PDF and a generated integration PDF.
- Medium confidence in PDF URL ingest because the downloader path is tested but no live URL was provided.
- Low-to-medium confidence in non-PDF formats until real samples are exercised.
