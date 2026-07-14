# PRD — 微信收藏助手到 LLM Wiki

## 1. 背景

用户在微信生态里有大量信息来源：微信公众号文章、Bilibili 链接、小红书图文、抖音视频、网页文章、PDF、截图、个人笔记。传统做法是收藏、发给文件传输助手、保存到浏览器书签或 Obsidian，但这些信息最终容易变成死链接、碎片、重复摘要和不可追溯的临时问答。

本项目目标是把“转发收藏”变成“自动沉淀”：用户只负责把链接/图片/文件转发到一个固定入口，系统负责离线备份、解析、转写、标准化、编译到 LLM Wiki，并可选发布到 WeKnora 等下游用于检索问答。

## 2. 一句话目标

构建一个自托管的微信收藏摄入系统，将用户主动提交的多平台内容离线归档，并编译成可追溯、可演化、可查询的 LLM Wiki。

## 3. 目标用户

第一阶段：个人用户，主要是项目 owner 自用。

第二阶段：小团队，允许多人提交链接，共享一个知识库。

第三阶段：产品化用户，提供微信入口、小程序入口、Web 收件箱、权限和多知识库。

## 4. 核心场景

### 场景 A：微信公众号文章收藏

用户在微信中看到一篇公众号文章，转发给固定入口。系统保存原文 URL、HTML、正文 Markdown、图片、封面、作者、公众号名、发布时间，生成 source page，并按配置可选发布到 WeKnora 等 sink。

### 场景 B：Bilibili 视频收藏

用户转发 B 站视频链接。系统保存链接、标题、UP 主、简介、封面、字幕。如果有字幕，优先下载字幕；如果没有字幕，下载音频并调用转写模型生成 transcript。最终生成 `transcript.md` 和 source page。

### 场景 C：小红书图文收藏

用户转发小红书链接。系统保存图文、作者、标题、正文、图片、评论占位。若解析失败，则至少保留 URL、截图、错误信息。

### 场景 D：抖音视频收藏

用户转发抖音视频链接。系统保存视频元数据、标题、作者、封面、视频文件或视频 URL、音频转写文本。若下载失败，则保留 URL 和失败原因。

### 场景 E：个人笔记

用户向入口发送一段文字或 Markdown。系统把它保存到 `raw/notes/` 或 `raw/personal/`。如果是个人观点，则写入 concept 页的 My Position，不参与外部事实背书。

### 场景 F：文件/文档收藏

用户向入口发送 PDF、Office、EPub、CSV、JSON、XML、ZIP 等文件，或发送指向这类文件的 URL。系统先保存原始文件到 RawPackage，再使用文件 adapter 转 Markdown，生成 source page，并按配置可选发布到下游 sink。文件 URL 不由转换器直接抓取，必须先经过本项目的下载、归档、hash 和 failure 记录流程。

### 场景 G：查询与合成

用户问：“根据我的知识库，帮我整理 LLM Wiki 和传统 RAG 的区别。”系统读取 Wiki 层，追溯 sources，生成答案并保存到 outputs。

### 场景 H：Wiki 知识维护

用户提交一篇新 source 后，系统不是只生成摘要，而是把新 source 中的概念和实体作为候选项沉淀下来。系统先生成可审查的维护计划，说明哪些 concept/entity 页面建议新建、更新、跳过或等待合并确认。低风险的新页面可以作为 low-confidence 草稿创建；概念/实体合并、改名、去重和置信度提升必须等待用户确认。

## 5. 非目标

MVP 不做：

- 大规模批量爬虫。
- 绕过平台登录/验证码/风控。
- 公开视频号、小红书、抖音的全量账号抓取。
- 完整前端 UI。
- 多用户权限系统。
- 自动发布内容到外部平台。
- 默认启用云端文档解析、云 OCR、远程 LLM 或其它付费能力。
- 静默批量改写 concept/entity 页面。
- 把“无向量库”作为目标本身；外部检索系统可以作为下游 sink 存在。

## 6. 功能需求

### F1 URL 收件箱

- 支持 `POST /api/v1/items` 提交 URL。
- 支持 note、tags、source_hint、priority。
- 返回 item_id 和状态。
- 支持查询 item 状态。

### F2 平台识别

识别：

- 微信公众号文章：`mp.weixin.qq.com`
- Bilibili：`bilibili.com`、`b23.tv`
- 小红书：`xiaohongshu.com`、`xhslink.com`
- 抖音：`douyin.com`、`iesdouyin.com`
- 文件 URL：PDF/DOCX/PPTX/XLSX/EPub/CSV/JSON/XML/ZIP 等可安全识别的文件链接
- 普通网页

### F3 RawPackage

每个 item 创建一个 raw package：

```text
raw/<platform>/<date-slug-hash>/
  metadata.json
  content.md
  original.html
  assets/
  archive/
  failure.json
```

### F4 平台解析器

所有平台 parser 必须实现统一接口：

```python
class BaseAdapter:
    def can_handle(url: str) -> bool
    async def fetch(url: str) -> ParsedItem
```

ParsedItem 必须包含：

- title
- url
- platform
- author
- published_at
- collected_at
- media_type
- text
- markdown
- images
- videos
- audios
- transcript
- raw_metadata
- warnings

文件 parser 使用同一 `ParsedItem` 输出。MarkItDown 可以作为文件 parser 的内部转换工具，但只能读取已经保存到 RawPackage 的本地文件副本或受控 stream，不能直接抓取外部 URL。

### F5 Wiki 编译器

把 ParsedItem 编译为：

- `wiki/sources/<slug>.md`
- 更新 `wiki/index.md`
- 更新 `wiki/log.md`
- 可选创建 `wiki/concepts/` 和 `wiki/entities/`

Wiki 编译器的增强阶段必须遵循：

- LLM 可以生成 summary、key points、concept/entity candidates、related questions 和 confidence notes。
- concept/entity candidates 必须有 evidence anchors、confidence 和 review status。
- candidates 先进入 dry-run 维护计划；合并、改名、去重必须等待用户确认。
- 个人写作只可作为用户立场来源，不参与外部事实的 source_count 或 high-confidence 自动晋升。
- 高价值 query / synthesis 输出必须保存到 `knowledge-base/outputs/`。

长文档可在文件 adapter 之后生成 `document_tree.json` 这类结构化目录树，用于后续 digest、查询和证据定位；它不能替代 RawPackage，也不能绕过本项目下载、归档和 hash 流程。

### F6 Optional Sync / Publish

- MVP 默认不启用外部 sink，本地 Raw/Wiki 完成即记录 `sync_status: skipped`。
- WeKnora 作为可选 sink，可通过 `SYNC_SINKS=weknora` 使用 manual knowledge API 发布 Markdown。
- source page frontmatter 记录聚合 `sync_status` / `sync_targets`；外部 sink ID 进入 `wiki/.sync/<slug>.json`。
- legacy `weknora_*` 字段在迁移期保留兼容，不作为新的通用契约。

### F7 健康检查

`scripts/wiki_lint.py` 检查：

- YAML frontmatter
- hash 是否变化
- broken links
- stub pages
- duplicate URL
- stale pages
- Sync / publish status

### F8 Wiki-first 查询

- 查询时先读取 `wiki/index.md`。
- 定位相关 source/concept/entity/synthesis 页面。
- 核心结论必须回到 `wiki/sources/` 或 RawPackage 证据层。
- 输出必须包含 Confidence Notes。
- 高价值答案必须持久化到 `knowledge-base/outputs/` 并写入 `wiki/log.md`。

## 7. 非功能需求

- 所有网络请求 timeout 默认 20 秒。
- 平台 parser 失败不得影响整个 worker。
- 所有任务可重试。
- 所有原始内容可在本地文件系统定位。
- 所有生成内容必须可 git diff。
- `.env` 管理密钥。
- 支持离线运行 wiki lint。
- 未配置 AI provider 或 sync sink 时，本地 Raw/Wiki 流程仍必须完成并记录 skipped/warnings。
- 远程 AI、OCR、文档解析和 sync 能力必须显式配置，不能作为隐藏默认路径。

## 8. 成功标准

MVP 成功标准：

1. 提交普通网页 URL 后，生成 raw package、source page、log，并同步 WeKnora。
2. 提交微信公众号 URL 后，至少保存 URL、HTML/正文、图片占位、source page。
3. 提交 Bilibili URL 后，至少保存元数据和字幕/转写占位。
4. `python scripts/wiki_lint.py` 能输出报告。
5. 所有 source page 都可在 Obsidian 中浏览。
6. WeKnora 中可检索同步后的 Markdown 内容。
7. P2.1 完成后，新 source 可生成结构化 candidates 和 dry-run concept/entity 维护计划。
8. Wiki-first query helper 能生成 source-grounded 输出并保存到 outputs。
