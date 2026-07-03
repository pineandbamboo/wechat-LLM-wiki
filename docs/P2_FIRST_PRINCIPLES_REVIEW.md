# P2 First-Principles Review — OpenKB / PageIndex Lessons

Status: **Decision record for P2.1 planning**
Last updated: 2026-07-03

## 1. First principles

This project is not primarily a crawler, a vector database wrapper, or a clone
of OpenKB/PageIndex. Its core job is:

> Turn user-submitted external materials into a traceable, maintainable,
> reviewable, and long-lived local knowledge base.

Every borrowed idea must preserve these invariants:

1. **Evidence must not be lost.** RawPackage is the evidence layer. It cannot be
   replaced by summaries, embeddings, LLM output, or downstream sink records.
2. **Knowledge must be compiled.** The Wiki layer is not a cache. It is the
   durable structured knowledge layer that should improve over time.
3. **AI output can process, not endorse.** LLM summaries, candidates, links, and
   claims need provenance, evidence anchors, confidence, and review state.
4. **High-impact mutations must be reviewable.** Concept/entity merge, rename,
   deduplication, and confidence promotion cannot happen silently.
5. **Remote services are opt-in.** Cloud parsing, OCR, LLM calls, and external
   sync targets must be explicitly configured and must not become hidden defaults.

## 2. What to borrow from OpenKB

OpenKB's valuable idea is the Wiki-first compile loop:

```text
source page
-> summary / key points
-> concept candidates / entity candidates
-> index / log
-> query reads wiki first, then source evidence
```

This matches the project's original direction and should inform P2.1.

Borrow:

- Compile during ingest instead of waiting for query-time RAG assembly.
- Treat summary/concept/entity/index/log as durable Wiki artifacts.
- Make query paths read Wiki pages first and fall back to sources for evidence.
- Treat reports, slides, briefs, and generators as downstream Outputs/sinks.
- Keep Obsidian-compatible Markdown and wikilinks as a publishing surface.

Do not borrow blindly:

- Do not replace this repository with OpenKB as a framework.
- Do not let an LLM silently rewrite many concept/entity pages.
- Do not weaken Raw/Wiki/Outputs separation to match another project's layout.

The local rule is:

```text
LLM proposes -> rules validate -> planner emits a plan -> safe creates may apply
-> merges/renames/dedup require user confirmation
```

## 3. What to borrow from PageIndex

PageIndex's valuable idea is not "no vector database." Its useful contribution
is that long documents need structure before knowledge compilation:

```text
long PDF/report
-> content.md
-> document_tree.json
-> source page references tree
-> digest/planner reads tree summaries and page ranges
```

Borrow:

- A tree/outline artifact for long documents.
- Node IDs, headings, page ranges, and node summaries as evidence routing data.
- Tree-first retrieval for long PDFs/reports before reading full text.
- Recursive section/page-range refinement instead of fixed chunking as the only
  unit.

Place this under document ingest / AI capability work, not directly inside the
P2.1 concept/entity planner. P2.1 should consume structure when available.

Do not borrow blindly:

- Do not treat "No Vector DB" as doctrine. WeKnora and other retrieval sinks can
  remain useful downstream systems.
- Do not make PageIndex Cloud or remote OCR/parser APIs default.
- Do not let any converter or parser fetch external URLs directly. External URLs
  still go through this project's download/archive/hash/failure pipeline first.
- Do not add an unverified TypeScript SDK as a dependency decision.

## 4. P2.1 decision

The phrase "concept/entity LLM extraction" is too broad for the next milestone.
P2-Digest core already produces review-only concept/entity candidates on source
pages. The missing product loop is candidate lifecycle management.

The next P2.1 path is:

1. **P2.1a Structured candidates**
   Persist digest candidates as machine-readable data with evidence anchors,
   confidence, matched page slug, and review status.
2. **P2.1b ConceptEntityPlanner**
   Read candidates plus existing wiki metadata and emit a dry-run plan:
   `create_concept`, `update_concept`, `create_entity`, `update_entity`,
   `skip`, or `needs_user_merge`.
3. **P2.1c Safe creates**
   Allow opt-in creation of new low-confidence concept/entity draft pages with
   source provenance. Do not auto-merge.
4. **P2.1d Merge/rename/dedup plan-only**
   Emit proposed merges or updates and wait for user confirmation.
5. **P2.1e Wiki-first query helper**
   Implement the query rule as code: index -> relevant wiki pages -> source
   evidence -> persisted output.

## 5. Acceptance boundaries

P2.1 is acceptable only if:

- RawPackage remains unchanged by digest/planner work.
- LLM-generated candidates are marked as generated and evidence-anchored.
- Candidate confidence defaults to low unless evidence justifies otherwise.
- Personal-writing sources do not count as external fact support.
- New concept/entity pages include provenance and review state.
- Merge/dedup/rename actions are never applied without explicit confirmation.
- `wiki_lint` stays clean after safe-create and planner runs.

## 6. Priority

Recommended next implementation order:

```text
P2.1a structured digest candidates
P2.1b ConceptEntityPlanner dry-run
P2.1c safe low-confidence creates
P2.1d merge/dedup plan-only workflow
P2.1e wiki-first query helper
Later: document_tree.json for long documents under P1.3/P-AI
```
