---
type: evaluation-report
generated_by: llm
created_at: 2026-07-03
topic: OpenKB / PageIndex methods for wechat-LLM-wiki P2.1
confidence: medium
sources:
  - knowledge-base/wiki/sources/chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz.md
  - knowledge-base/raw/wechat_article/20260703-002212-wechat_article-https-mp-weixin-qq-com-s-1odb-q5-hgs-60cc45ea/parsed.json
  - docs/PROGRESS.md
  - docs/IMPLEMENTATION_PLAN.md
  - docs/SYNC_LAYER_REDESIGN.md
  - docs/AI_CAPABILITY_INTERFACES.md
  - https://github.com/VectifyAI/OpenKB
  - https://github.com/VectifyAI/PageIndex
---

# OpenKB / PageIndex 对 P2.1 的借鉴评估

## Processing Result

- URL: `https://mp.weixin.qq.com/s/1OdB_Q5-hGSrekq3QhEIeg`
- Item: `60cc45ea-1c8b-43b0-b86a-ee43209b0459`
- Status: `synced`
- Source page: `knowledge-base/wiki/sources/chai-jie-kai-yuan-zhi-shi-ku-openkb-karpathyde-wiki-li-nian-ru-he-bei-pageindexz.md`
- RawPackage: `knowledge-base/raw/wechat_article/20260703-002212-wechat_article-https-mp-weixin-qq-com-s-1odb-q5-hgs-60cc45ea`
- WeKnora: `skipped`
- Digest: `skipped`, because this run explicitly disabled external LLM transfer.
- Parsing note: text extraction succeeded via `playwright_ephemeral`; `httpx` was blocked by WeChat verification. `parsing_status: partial` is caused by image hotlink risk, not by missing article text.

## P2 / P2.1 Current State

P2.1 is partially landed as "P2-Digest core":

- Implemented: source pages, local Markdown, and text inputs can trigger `DigestService`.
- Implemented: digest can write Summary, Key Points, concept candidates, entity candidates, evidence anchors, related questions, limitations, confidence notes, and provenance frontmatter.
- Implemented: no-key or disabled-provider path degrades to `digest_status: skipped` without blocking Raw/Wiki ingest.
- Not complete: candidates are not yet promoted into durable `wiki/concepts/` and `wiki/entities/` pages.
- Not complete: cross-source merge/update planning, user-confirmed concept/entity merge, P2.2 QUESTIONS matching, and P2.4 Reflect are still future work.
- Design only: P-Sync and P-AI describe the right modular direction, but are not implemented yet.

So the accurate status is: P2.1 has a working digest/candidate foundation, but the actual Wiki-maintenance loop is not complete.

## Article Method Summary

The article frames OpenKB as a Wiki-first alternative to traditional RAG:

- Instead of chunking everything and waiting for query-time vector retrieval, documents are compiled during ingest into wiki pages.
- Short documents become Markdown; long PDFs become a tree/index with page ranges.
- The wiki layer includes source/summary pages, concept pages, entity pages, index, and log.
- Query reads the wiki first, then falls back to original documents for evidence.
- PageIndex is the long-document layer: it builds a table-of-contents-like semantic tree and retrieves by tree/page range.
- OpenKB is the upper application layer: it compiles raw documents into a persistent, interlinked knowledge base and then powers query/chat/generators.

The official OpenKB README currently describes this in very similar terms: it compiles raw documents into a structured interlinked wiki, generates summaries/concepts/entities/cross-links, and supports Obsidian-compatible Markdown. The official PageIndex README currently emphasizes vectorless, reasoning-based retrieval through hierarchical tree indexes, with self-hosted local parsing and optional cloud OCR/tree-building for harder PDFs.

## What We Should Borrow

1. Add a candidate-to-page promotion planner.

Current P2.1 stops at candidates inside a source page. The OpenKB-style loop says the important next step is deciding which existing concept/entity pages should be updated, which new pages should be created, and which links/index entries should change. For this project, that should be a planner first, not silent mutation.

Recommended shape:

- Input: one new source page plus existing concept/entity metadata.
- Output: `create_concept`, `update_concept`, `create_entity`, `update_entity`, `skip`, `needs_user_merge`.
- Rule: merge/dedup still requires explicit user confirmation, matching `AGENTS.md`.
- Tests: fixture source page with concept/entity candidates, existing concept page, and expected plan.

2. Persist digest results as structured data, not only rendered Markdown sections.

Right now `DigestService` renders candidates into source page sections. That is readable, but weak for later automation. Add machine-readable `digest_candidates` or a sidecar JSON keyed by `content_sha256 + model`.

Useful fields:

- name
- kind: `concept | entity`
- evidence anchor ids
- confidence
- proposed action
- matched existing page slug, if any
- review status: `candidate | accepted | rejected | merged`

3. Borrow long-document tree indexing, but put it in P1.3/P-AI, not directly in P2.1.

PageIndex's useful idea is not "replace RAG"; it is "long documents need structure before knowledge compilation." For this repo, the natural place is an optional `DocumentStructureAdapter` after RawPackage archival and local conversion:

- short document: RawPackage original file -> `content.md` -> source page -> digest
- long PDF/report: RawPackage original file -> `content.md` plus `document_tree.json` -> source page links to tree -> digest reads tree summaries before deciding concepts/entities

Keep the default local-first. PageIndex Cloud or any OCR/cloud parser must be explicit opt-in under P-AI.4, because project policy rejects hidden paid/remote document processing.

4. Make query explicitly wiki-first, evidence-second.

The project already has this rule in `AGENTS.md`, but OpenKB makes the product shape clearer:

- first read `wiki/index.md`
- then relevant source/concept/entity pages
- then RawPackage/source extracted content only for evidence gaps
- persist high-value answers to `outputs`

This should become an actual query helper script/API rather than only an instruction.

5. Treat generators as downstream surfaces.

OpenKB has query/chat/skill/deck style outputs. This maps cleanly to this repo's Outputs layer and future sinks:

- Keep local wiki as source of truth.
- Put reports, briefs, and slide decks under `knowledge-base/outputs/`.
- Treat Obsidian/Feishu/WeKnora as publish/sync targets, not as the primary knowledge asset.

6. Borrow `watch raw/` only for local folders, not external crawling.

An `openkb watch` style workflow is useful for `raw/uploads`, `raw/documents`, or a local inbox directory. It should not become account history scraping or batch platform crawling.

## What We Should Not Borrow Blindly

- Do not replace all retrieval with "no vector DB" as a doctrine. WeKnora can remain a downstream retrieval engine while the local wiki becomes the durable knowledge layer.
- Do not make PageIndex Cloud or any remote parser the default. Local/open-source first is still the right project boundary.
- Do not let an LLM automatically rewrite many concept/entity pages without review states and provenance. This repo has stronger requirements around confidence, contradictions, personal-writing separation, and merge confirmation.
- Do not blur Raw and Wiki ownership. OpenKB examples use `raw/`, `source/`, and `wiki/` terminology differently; this project should preserve its Raw/Wiki/Outputs separation.
- Do not import the TypeScript PageIndex SDK claim as a dependency decision yet. The article mentions `@fastrag/pageindex`, but this run did not independently verify that package.

## Suggested Next P2.1 Work Items

1. `P2.1a`: Add structured digest sidecar/frontmatter for candidates, with review status and evidence anchors.
2. `P2.1b`: Add `ConceptEntityPlanner` that reads source candidates plus existing wiki pages and emits a dry-run plan.
3. `P2.1c`: Add an opt-in command to apply safe creates only: new low-confidence concept/entity pages with source provenance; merges remain plan-only.
4. `P2.1d`: Add tests for provenance, no high-confidence auto-promotion, personal-writing exclusion, and merge-plan-only behavior.
5. `P2.1e`: Add a query helper that implements wiki-first, source-grounded answers and persists outputs.
6. Later, under P1.3/P-AI: add long-document structure artifacts for long PDFs and scanned/complex documents.

## Confidence Notes

- Confidence is `medium`: the article was ingested successfully and official OpenKB/PageIndex READMEs were checked, but OpenKB/PageIndex were not run locally.
- The article is a secondary source; project recommendations rely on cross-checking against this repo's docs and current code shape.
- The source page's digest is skipped in this run because external LLM transfer was intentionally disabled.
- Text extraction appears complete enough for this evaluation. Image content was not OCRed, and image URLs may expire or hotlink-fail.
