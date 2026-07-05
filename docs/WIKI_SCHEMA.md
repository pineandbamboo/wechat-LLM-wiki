# Wiki Schema

## 1. Item

```json
{
  "id": "uuid",
  "original_url": "string",
  "normalized_url": "string",
  "platform": "wechat_article|bilibili|xiaohongshu|douyin|web|pdf|document|note|personal",
  "media_type": "article|video|image_text|pdf|document|note|unknown",
  "title": "string|null",
  "status": "string",
  "note": "string|null",
  "tags": ["string"],
  "raw_path": "string|null",
  "source_page_path": "string|null",
  "sync_status": "string|null",
  "sync_detail": {},
  "weknora_knowledge_id": "string|null",
  "error_message": "string|null",
  "retry_count": 0,
  "created_at": "datetime",
  "updated_at": "datetime"
}
```

## 2. ParsedItem

```json
{
  "title": "string",
  "platform": "string",
  "source_url": "string",
  "canonical_source": "string",
  "author": "string|null",
  "publisher": "string|null",
  "published_at": "date|null",
  "collected_at": "datetime",
  "language": "zh-CN",
  "media_type": "article|video|image_text|note|pdf|document",
  "text": "string|null",
  "markdown": "string|null",
  "summary_hint": "string|null",
  "images": [
    {"url":"string", "local_path":"string|null", "alt":"string|null"}
  ],
  "videos": [
    {"url":"string", "local_path":"string|null", "duration":null}
  ],
  "audios": [
    {"url":"string", "local_path":"string|null", "duration":null}
  ],
  "transcript": "string|null",
  "raw_metadata": {},
  "warnings": ["string"]
}
```

## 3. SourcePage frontmatter

```yaml
---
type: source
title: ""
slug: ""
platform: ""
source_url: ""
canonical_source: ""
author: null
publisher: null
published_at: null
collected_at: ""
language: zh-CN
media_type: article
raw_path: ""
raw_sha256: ""
content_sha256: ""
processed: true
parsing_status: success
sync_status: pending
sync_targets: []
weknora_sync_status: pending
weknora_knowledge_id: null
confidence: low
tags: [source]
graph-excluded: false
generated_by: llm
digest_status: pending
digest_model: null
digest_content_sha256: null
digest_generated_at: null
digest_warnings: []
digest_candidates: []
questions_checked_at: null
question_matches: []
ai_enrichment: {}
---
```

`weknora_sync_status` / `weknora_knowledge_id` remain for compatibility during
the sync MVP. New code should treat `sync_status`, `sync_targets`, and
`knowledge-base/wiki/.sync/<slug>.json` as the generic publish-layer contract.

## 3.1 DigestCandidate

Digest candidates are machine-readable review items generated from a source
page. They are not durable concept/entity pages until accepted or safely
created.

```json
{
  "id": "source-slug:C1",
  "kind": "concept|entity",
  "name": "string",
  "description": "string|null",
  "evidence": ["E1"],
  "confidence": "low|medium|high",
  "matched_slug": "string|null",
  "proposed_action": "create_concept|update_concept|create_entity|update_entity|skip|needs_user_merge|null",
  "review_status": "candidate|accepted|rejected|merged",
  "generated_by": "llm",
  "model": "string|null",
  "content_sha256": "string",
  "external_fact_support": true
}
```

Rules:

- `confidence` defaults to `low`.
- `evidence` must reference source-page evidence anchors.
- personal-writing candidates use `proposed_action: skip`, remain review-only, and set `external_fact_support: false`.
- `needs_user_merge` must never be applied automatically.

## 3.2 ConceptEntityPlan

```json
{
  "source_slug": "string",
  "created_at": "datetime",
  "content_sha256": "string",
  "actions": [
    {
      "candidate_id": "string",
      "action": "create_concept|update_concept|create_entity|update_entity|skip|needs_user_merge",
      "target_slug": "string|null",
      "reason": "string",
      "evidence": ["E1"],
      "requires_confirmation": true,
      "kind": "concept|entity",
      "candidate_name": "string",
      "description": "string|null",
      "source_slug": "string",
      "source_path": "string"
    }
  ]
}
```

Actions that merge, rename, deduplicate, or promote confidence must set
`requires_confirmation: true`.

## 3.3 QuestionMatch

Question matches are deterministic candidate links between a source page and
open questions in `wiki/QUESTIONS.md`. They are not answers and do not resolve
questions automatically.

```json
{
  "id": "question-slug",
  "question": "string",
  "matched_terms": ["string"],
  "score": 2,
  "status": "candidate"
}
```

Rules:

- Matches are keyword candidates only.
- Source pages record `questions_checked_at` even when no questions match.
- Resolved-question movement still requires explicit review.

## 4. ConceptPage frontmatter

```yaml
---
type: concept
title: ""
slug: ""
aliases: []
date: ""
updated: ""
source_count: 0
confidence: low
domain_volatility: medium
last_reviewed: ""
tags: [concept]
generated_by: llm
review_status: candidate
supporting_sources: []
---
```

## 5. EntityPage frontmatter

```yaml
---
type: entity
title: ""
slug: ""
aliases: []
entity_type: person
date: ""
updated: ""
source_count: 0
confidence: low
tags: [entity]
generated_by: llm
review_status: candidate
supporting_sources: []
---
```

## 6. SynthesisPage frontmatter

```yaml
---
type: synthesis
title: ""
slug: ""
date: ""
updated: ""
source_count: 0
confidence: low
tags: [synthesis]
generated_by: llm
---
```
