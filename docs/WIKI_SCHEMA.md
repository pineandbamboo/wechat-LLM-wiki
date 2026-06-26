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
weknora_sync_status: pending
weknora_knowledge_id: null
confidence: low
tags: [source]
graph-excluded: false
generated_by: llm
---
```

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
