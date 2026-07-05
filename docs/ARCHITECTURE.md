# Architecture

## 1. 总览

```text
┌─────────────────────────────────────────────────────────────┐
│                        Entry Layer                           │
│  微信公众号 webhook / 文件传输助手 RPA / Web API / CLI        │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                       Inbox Layer                            │
│  items table / task state / retry / source_hint / note        │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                   Input Routing Layer                        │
│  url / file / text dispatch; no content parsing               │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    Classification Layer                      │
│  URL platform detection / file type detection / duplicate     │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      Archive Layer                           │
│  RawPackage / ArchiveBox / original html / assets / hash      │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                       Adapter Layer                          │
│  WeChatArticle / Bilibili / Xiaohongshu / Douyin / Web / File │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    Normalization Layer                       │
│  Markdown / metadata / transcript / images / warnings         │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    LLM Wiki Compiler                         │
│  source page / concepts / entities / QUESTIONS / index / log  │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    Retrieval / QA Layer                      │
│  Optional sinks: WeKnora / Feishu / Obsidian / RAG engines     │
└─────────────────────────────────────────────────────────────┘
```

## 2. 组件

### Entry Layer

入口层只负责接收，不负责解析。

MVP 入口：

- REST API：`POST /api/v1/items`
- CLI：`python scripts/ingest_url.py <url>`

后续入口：

- 微信公众号 webhook。
- 文件传输助手 RPA。
- 小程序。
- 浏览器扩展。

### Input Routing Layer

输入分流层只判断输入形态，不直接解析正文，不写 RawPackage 以外的内容，也不写 Wiki。

分流结果：

- `url`：进入 URL 平台识别和现有 platform adapter 体系。
- `file`：进入文件类型识别，先保存原始文件到 RawPackage，再由文件 adapter 转 Markdown。
- `text`：进入 note/personal 流程。

边界：

- 文件转 Markdown 可以使用 MarkItDown，但 MarkItDown 只能读取 RawPackage 内的本地文件副本或受控 stream。
- 链接仍由本项目自己的 URL pipeline 处理 timeout、user-agent、重试、归档、failure.json 和 raw hash。
- 即使输入是 PDF/DOCX 链接，也先按 URL 流程下载并保存原始响应，再把本地副本交给文件 adapter；禁止让 MarkItDown 直接 `convert(url)` 抓取外部链接。

### Inbox Layer

用 SQLite 保存任务状态。

表：`items`

核心字段：

- id
- original_url
- normalized_url
- platform
- media_type
- title
- status
- raw_path
- source_page_path
- sync_status / sync_detail
- legacy weknora status fields during migration
- error_message
- error_type
- error_retryable
- error_details
- retry_count
- created_at
- updated_at

### Classification Layer

职责：

1. URL 规范化。
2. 短链展开。
3. 平台识别。
4. 文件类型识别：扩展名、MIME、magic bytes。
5. 去重检测。
6. source_hint 处理。

### Archive Layer

职责：

1. 创建 RawPackage 目录。
2. 调 ArchiveBox 保存网页。
3. 保存原始响应 HTML。
4. 保存上传文件或下载得到的原始文件。
5. 保存媒体和图片。
6. 保存 metadata.json。
7. 计算目录级 SHA-256。

ArchiveBox 不是强依赖。若未配置 ArchiveBox，系统仍应本地保存 fetched HTML 和 metadata。

### Adapter Layer

每个平台一个 adapter。

Adapter 必须只做“解析与抽取”，不直接写 Wiki，不直接同步 WeKnora。

输出统一 `ParsedItem`。

文件 adapter：

- PDF/Office/EPub/CSV/JSON/XML/ZIP 等本地文件优先通过 MarkItDownDocumentAdapter 转 Markdown。
- MarkItDown 是 adapter 内部实现细节，不拥有 RawPackage、WikiCompiler 或 WeKnoraSync。
- 默认使用本地开源 converter；Azure Document Intelligence、Azure Content Understanding、LLM OCR/vision、音频转写等远程或付费能力必须显式配置，不能作为默认路径。
- 转换结果必须补齐 `source_url`、`canonical_source`、`media_type`、`raw_metadata`、`warnings` 和稳定 `content_hash`，再返回 `ParsedItem`。

网页 adapter：

- 普通网页继续以 trafilatura/readability/BeautifulSoup 等正文抽取为主。
- MarkItDown HTML converter 只可作为低优先级 fallback 或离线对比工具，不能覆盖微信等平台特化解析。

### Normalization Layer

职责：

1. 清洗正文。
2. 生成 Markdown。
3. 生成 frontmatter 候选字段。
4. 统一图片引用路径。
5. 统一 transcript 格式。
6. 记录 warnings。

### LLM Wiki Compiler

职责：

1. 从 ParsedItem + RawPackage 生成 source page。
2. 基于 source page 运行 digest，生成 summary、key points、concept/entity candidates、evidence anchors、related questions、limitations 和 confidence notes。
3. 将 candidates 结构化保存，供后续计划、审阅和重算。
4. 读取现有 concept/entity 元数据，生成 dry-run 维护计划。
5. 安全创建低置信 concept/entity 草稿；merge、rename、dedup、confidence promotion 必须等待用户确认。
6. 检查 QUESTIONS。
7. 更新 index 和 overview。
8. 写 log。

当前 P2-Digest core 已能生成 source-page candidates；下一步是 candidate lifecycle，而不是静默批量改写 Wiki。LLM 只负责提出候选和理由，规则层负责校验、provenance、review state 和无 key 降级。

### Document Structure Layer

长文档结构化是文件/文档摄入的增强层，不属于 P2.1 的核心职责。

职责：

1. 对长 PDF/report 等材料，在 RawPackage 归档和本地转换之后生成 `document_tree.json`。
2. 记录 node id、heading、page range、node summary 和 evidence pointer。
3. source page 引用该 tree；digest/planner/query 可以读取 tree 摘要和页范围来定位证据。

约束：

- `document_tree.json` 是派生 artifact，不能替代 RawPackage 原文。
- PageIndex Cloud、远程 OCR、Azure DI、LLM vision 等能力只能作为显式配置的 provider。
- 外部文件 URL 仍必须先由本项目下载、归档、记录 headers/status/hash，再进入文档结构化。

### Sync / Publish Layer

> 设计重构中。详见 `docs/SYNC_LAYER_REDESIGN.md`。

同步层不再写死 WeKnora，而是把一篇编译好的 source page 发布到任意多个**可插拔下游目标（sink）**：WeKnora、飞书多维表格、Obsidian vault、其它检索引擎等。

MVP 实现边界：默认 `SYNC_SINKS` 为空，不触碰任何外部服务；本地 Raw/Wiki 成功后记录 `sync_status: skipped`。WeKnora 只是 `SYNC_SINKS=weknora` 时启用的可选 sink。

职责：

1. compiler 产出 `WikiDocument`（只含本地资产，不含外部引擎 ID）。
2. `SyncDispatcher` 按配置遍历启用的 sink，对每个 sink 做幂等 `upsert`。
3. 聚合各 sink 结果，写 `knowledge-base/wiki/.sync/<slug>.json` 与 `log.md`。
4. 单个 sink 失败可重试，不影响其它 sink。

约束：

- 同步层在 source page 落盘**之后**运行，任何 sink 失败都不回滚本地 Raw/Wiki。
- 外部引擎内部 ID 只存 sync-state 文件，不写进 source frontmatter。
- WeKnora 退化为众多 sink 之一，行为与重构前等价。

> 与 AI 能力的关系：sink 输入 `WikiDocument` 中的 summary/tags/concepts 字段由 AI 能力层产出，见 `docs/AI_CAPABILITY_INTERFACES.md`。

## 3. 状态机

```text
received
  -> classified
  -> raw_package_created
  -> archived
  -> parsed
  -> transcribed
  -> normalized
  -> hashed
  -> source_compiled
  -> wiki_compiled
  -> questions_checked
  -> index_updated
  -> log_written
  -> sync_published
  -> indexed
```

失败状态：

```text
failed
```

可重试状态：

- archived
- parsed
- transcribed
- sync_published

不可重试但可人工修复状态：

- duplicate
- unsupported
- blocked_by_login
- blocked_by_captcha

## 4. 数据流

### URL ingest

```text
API receives URL
  -> insert item
  -> input router dispatches url
  -> classify URL platform
  -> create raw package
  -> archive URL
  -> adapter.fetch
  -> normalizer.to_markdown
  -> raw package hash
  -> wiki compiler
  -> optional sync/publish
```

### File ingest

```text
API receives file
  -> input router dispatches file
  -> create raw package
  -> save original file under raw package
  -> infer file type
  -> MarkItDownDocumentAdapter.convert_local/convert_stream
  -> normalize
  -> raw package hash
  -> wiki compiler
  -> optional sync/publish
```

### File URL ingest

```text
API receives URL ending in PDF/DOCX/etc
  -> input router dispatches url
  -> classify as file-like URL when safe
  -> create raw package
  -> download with project-controlled HTTP client
  -> save original response under raw package
  -> infer file type from headers/path/magic bytes
  -> MarkItDownDocumentAdapter reads local raw copy
  -> normalize
  -> raw package hash
  -> wiki compiler
  -> optional sync/publish
```

### Text ingest

```text
API receives plain text
  -> save to raw/notes or raw/personal
  -> normalize
  -> wiki compiler
```

## 5. 错误处理

所有错误写入：

- items.error_message
- raw package `failure.json`
- `wiki/log.md`

错误结构：

```json
{
  "stage": "parsed",
  "error_type": "captcha_required",
  "message": "WeChat article requires verification",
  "url": "...",
  "retryable": false,
  "created_at": "..."
}
```

## 6. 安全与合规边界

- 只处理用户主动提交的链接。
- 不做账号批量采集。
- 不绕过验证码、登录、付费墙。
- 保存内容仅供个人知识管理。
- 对无法访问或需要权限的内容，记录失败原因。
- 所有 cookies/session 配置必须由用户显式提供，不写死在代码。
- 对文件摄入限制允许的目录、扩展名、MIME、大小和 URI scheme，避免任意文件读取。
- MarkItDown 只能处理已归档到 RawPackage 的本地副本或受控 stream，不直接访问外部 URL。
