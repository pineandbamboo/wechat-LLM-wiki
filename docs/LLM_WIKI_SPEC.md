# LLM Wiki Spec

## 1. 核心思想

LLM Wiki 与传统 RAG 的区别：

- RAG：查询时临时检索并推导。
- LLM Wiki：摄入时先把来源理解、抽取、编译成稳定的 Wiki 层，查询时读取已沉淀的结构化知识。

本项目采用“编译一次、持续维护”的设计。

P2.1 的第一性原理边界：

- LLM 负责提出摘要、要点、概念/实体候选和证据锚点。
- 规则层负责 schema 校验、provenance、review state、无 key 降级和 lint 约束。
- planner 负责把候选转成可审查计划。
- concept/entity 合并、改名、去重、置信度提升必须等待用户确认。

## 2. 三层目录

```text
knowledge-base/
├── raw/       # 原始来源，人类拥有，LLM 只读，只追加不修改
├── wiki/      # LLM 拥有和维护，结构化知识层
└── outputs/   # 查询、报告、lint、reflect 的持久化输出
```

## 3. Raw 层

Raw 层是证据层。它保存原始材料，永不被清洗覆盖。

推荐目录：

```text
raw/
├── wechat-articles/
├── bilibili/
├── xiaohongshu/
├── douyin/
├── web/
├── images/
├── videos/
├── transcripts/
├── notes/
├── personal/
├── uploads/
└── documents/
```

每个 RawPackage：

```text
YYYYMMDD-HHMMSS-platform-slug-hash/
├── metadata.json
├── content.md
├── original.html
├── transcript.md
├── assets/
├── archive/
└── failure.json
```

## 4. Wiki 层

```text
wiki/
├── index.md
├── log.md
├── overview.md
├── QUESTIONS.md
├── sources/
├── concepts/
├── entities/
├── synthesis/
└── templates/
```

### index.md

LLM 查询时优先读取的索引。包括：

- Recent Sources
- Key Concepts
- Key Entities
- Recent Synthesis
- Open Questions
- Stale Pages

### log.md

仅追加，不重写。格式：

```text
YYYY-MM-DD HH:MM | ingest | source=<slug> | status=success | note=...
```

### overview.md

高层综述和健康仪表盘：

- source 总数
- concept 总数
- high/medium/low confidence 数量
- unanswered questions 数量
- stale pages 数量
- failed sync 数量

### QUESTIONS.md

开放问题队列。格式：

```markdown
## Open Questions

- [ ] 问题正文（opened YYYY-MM-DD, tags: [...], related: [[concept-slug]]）

## Resolved Questions

- [x] 问题正文（resolved YYYY-MM-DD, answered_by: [[source-slug]]）
```

## 5. Source Page

每个外部来源或个人写作都对应一个 source page。

路径：

```text
wiki/sources/<slug>.md
```

必须包含：

```yaml
---
type: source
title: "标题"
slug: "source-slug"
platform: wechat_article | bilibili | xiaohongshu | douyin | web | pdf | document | note | personal
source_url: "https://..."
canonical_source: "https://..."
author: "作者"
publisher: "发布者"
published_at: "YYYY-MM-DD"
collected_at: "YYYY-MM-DDTHH:MM:SS"
language: zh-CN
media_type: article | video | image_text | note | pdf | document
raw_path: "raw/..."
raw_sha256: "..."
content_sha256: "..."
processed: true
parsing_status: success | partial | failed
sync_status: pending | success | partial | failed | skipped | unchanged
sync_targets: []
weknora_sync_status: pending | success | failed | skipped
weknora_knowledge_id: null
confidence: low | medium | high
tags: [source, platform/wechat]
graph-excluded: false
---
```

`weknora_*` fields are legacy compatibility fields during the P-Sync migration.
Generic publish state lives in `sync_status`, `sync_targets`, and
`wiki/.sync/<slug>.json`.

正文结构：

```markdown
# 标题

## Summary

## Key Points

## Source Metadata

## Extracted Content

## Transcript

## Images / Assets

## Concepts Extracted

## Entities Extracted

## Evidence

## Limitations

## Related Questions

## Processing Notes
```

### Candidate Lifecycle

Source page 中的概念/实体先是 candidate，不等于正式知识页。

状态：

```text
candidate -> accepted -> merged
candidate -> rejected
```

计划动作：

```text
create_concept
update_concept
create_entity
update_entity
skip
needs_user_merge
```

规则：

- candidate 必须带 evidence anchor。
- 新建页默认 `confidence: low`。
- 个人写作只进入 My Position / review-only，不参与外部 source_count。
- `needs_user_merge`、rename、dedup、confidence promotion 必须先输出方案并等待确认。

## 6. Concept Page

路径：

```text
wiki/concepts/<english-slug>.md
```

必须包含：

```yaml
---
type: concept
title: "中文主名称"
slug: "english-slug"
aliases: ["中文别名", "English Alias"]
date: YYYY-MM-DD
updated: YYYY-MM-DD
source_count: 0
confidence: low | medium | high
domain_volatility: high | medium | low
last_reviewed: YYYY-MM-DD
tags: [concept]
---
```

正文结构：

```markdown
# 中文主名称

## Definition

首行格式：中文名（English Name）是……

## Key Claims

## Supporting Sources

## Counter Evidence

## Contradictions

## My Position

## Evolution Log

## Confidence Notes

## Related Concepts
```

## 7. Entity Page

实体包括人物、工具、机构、论文、项目。

路径：

```text
wiki/entities/<english-slug>.md
```

正文结构：

```markdown
# Entity Name

## Description

## Entity Type

person | tool | institution | paper | project | company | platform

## Key Contributions

## Related Concepts

## Sources

## Notes
```

## 8. Synthesis Page

跨来源合成分析。

路径：

```text
wiki/synthesis/<topic>-synthesis.md
```

正文结构：

```markdown
# Topic Synthesis

## Thesis

## Evidence

## Counter-evidence

## Synthesis

## Confidence Notes

## Limitations

## Open Questions

## Sources
```

## 9. 命名规范

- 文件名使用英文小写连字符：`llm-wiki-vs-rag.md`。
- 中文标题写入 frontmatter 的 `title`。
- 中文概念通过 `aliases` 保留。
- wikilink 使用英文 slug：`[[llm-wiki]]`，如需中文显示用 `[[llm-wiki|LLM Wiki]]`。

## 10. Staleness

时效阈值：

- `domain_volatility: high`：90 天。
- `domain_volatility: medium`：180 天。
- `domain_volatility: low`：365 天。

高波动领域：AI 工具、平台接口、价格、法律政策、社交平台采集规则。

低波动领域：经典理论、历史材料、已发表论文基本信息。
