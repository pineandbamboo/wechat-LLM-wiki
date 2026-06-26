# WeKnora Integration

## 1. 定位

WeKnora 用作检索、问答、RAG 和 Wiki Mode 引擎。本地 Markdown Wiki 仍然是长期资产。

## 2. 同步对象

优先同步：

```text
knowledge-base/wiki/sources/<slug>.md
```

而不是 raw HTML。

原因：

- source page 已包含 metadata。
- source page 已保留 raw_path 和 hash。
- source page 可直接用于 RAG。
- source page 中的 Limitations、Confidence Notes 对检索很重要。

## 3. API

MVP 使用 manual knowledge API。

环境变量：

```text
WEKNORA_BASE_URL=
WEKNORA_API_KEY=
WEKNORA_KNOWLEDGE_BASE_ID=
```

如果未配置，则同步状态为 `skipped`。

## 4. 同步策略

- 本地 Wiki 写入成功后再同步 WeKnora。
- WeKnora 失败不回滚本地 Wiki。
- source page frontmatter 记录同步状态。
- 后续支持批量 resync。

## 5. TODO

- 根据真实 WeKnora API 校验 payload 字段。
- 支持 URL knowledge API。
- 支持删除/更新知识。
- 支持 knowledge_id 写回 source page。
