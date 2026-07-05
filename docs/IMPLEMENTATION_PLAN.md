# Implementation Plan for Codex

## 0. 工作方式

Codex 每次改动前必须先阅读：

- `README.md`
- `AGENTS.md`
- `docs/ARCHITECTURE.md`
- `docs/INGEST_WORKFLOW.md`
- `docs/WIKI_SCHEMA.md`

不要先做 UI。不要先做复杂平台爬虫。先把状态机、本地 Raw/Wiki 写入、可选 Sync / Publish 闭环跑通。

## P0 — 最小可运行闭环

### P0.1 SQLite 持久化

实现：

- `backend/app/db.py`
- `backend/app/repositories/items.py`
- SQLite schema migration

表：`items`。

测试：

- create item
- update status
- get item
- list items

### P0.2 平台识别

实现：

- `backend/app/ingest/classifier.py`

测试：

- mp.weixin.qq.com -> wechat_article
- bilibili.com -> bilibili
- b23.tv -> bilibili
- xiaohongshu.com -> xiaohongshu
- xhslink.com -> xiaohongshu
- douyin.com -> douyin
- .pdf URL -> pdf
- unknown -> web

### P0.3 RawPackage 写入

实现：

- `backend/app/ingest/raw_package.py`

功能：

- 生成目录名。
- 写 metadata.json。
- 写 content.md。
- 写 failure.json。
- 计算目录 hash。

### P0.4 普通 Web Adapter

实现：

- `backend/app/adapters/generic_web.py`

功能：

- httpx fetch。
- readability/trafilatura 可选。
- 生成 ParsedItem。
- 失败时结构化错误。

### P0.5 Wiki Source Compiler

实现：

- `backend/app/wiki/compiler.py`
- `backend/app/wiki/templates.py`

功能：

- 从 ParsedItem + RawPackage 生成 source page。
- 更新 index。
- 写 log。

### P0.6 WeKnora Sync

实现：

- `backend/app/clients/weknora.py`
- `backend/app/wiki/weknora_sync.py`

功能：

- manual knowledge API。
- 环境变量配置。
- 失败记录。

### P0.7 API

实现：

- `POST /api/v1/items`
- `GET /api/v1/items/{id}`
- `POST /api/v1/items/{id}/process`

MVP 可以同步处理，后续再换队列。

## P1 — 微信公众号和 Bilibili

### P1.1 WeChat Article Adapter

Status: implemented. Fixture-first parser is the deterministic core; Playwright browser fallback is enabled for user-submitted WeChat article URLs when direct fetch returns a verification page.

功能：

- 识别 mp.weixin.qq.com。
- fetch HTML。
- 提取 title、author、publisher、published_at、body。
- 图片 URL 保留。
- 遇到验证码/登录态写 warning。

### P1.2 Bilibili Adapter

Status: implemented. Metadata extraction and subtitle download are implemented through Bilibili APIs; login-gated subtitles use the generic cookie credential flow and fail with retryable `CredentialError` when user credentials are missing or stale.

功能：

- 解析 bvid。
- 获取页面 metadata。
- 发现并下载已有字幕。
- transcript.md 生成。
- 缺失/失效 cookie 时写结构化 failure，等待用户更新 cookie 后重试。

### P1.3 File / Document Ingest with MarkItDown

设计边界：

- Router 层分流 URL / file / text；分流层不解析内容。
- 链接继续走当前 URL pipeline 和平台 adapter。
- 文件先保存到 RawPackage，再用 MarkItDownDocumentAdapter 转 Markdown。
- PDF/DOCX 等文件 URL 必须先由项目 HTTP client 下载归档，再把本地 RawPackage 副本交给 MarkItDown；禁止直接 `convert(url)`。
- 默认只启用 MarkItDown 本地开源转换能力；远程/付费 OCR 或文档理解能力必须显式配置。

实现：

- `backend/app/ingest/input_router.py`
- `backend/app/ingest/file_classifier.py`
- `backend/app/services/markitdown_converter.py`
- `backend/app/adapters/document.py`
- `backend/app/adapters/pdf.py` 或 `DocumentAdapter` 中的 PDF 分支

功能：

- 支持 PDF 本地文件和 PDF URL 的最小闭环。
- 后续扩展 DOCX/PPTX/XLSX/EPub/CSV/JSON/XML/ZIP。
- 生成 `ParsedItem` 并记录 converter 名称、版本、MIME、文件大小、content_hash、warnings。
- 转换失败写结构化 `AdapterError` 和 `failure.json`。

测试：

- router 分流 URL / file / text。
- FileClassifier 识别 PDF、DOCX、未知文件。
- AdapterFactory 中 `Platform.pdf` 不 fallback 到 GenericWebAdapter。
- mock MarkItDown converter，验证 ParsedItem 字段。
- PDF ingest 完整链路：RawPackage 原始文件、`content.md`、`parsed.json`、source page frontmatter、WeKnora skipped/success。
- MarkItDown 缺失、转换失败、空内容、超大文件的 failure 测试。
- 微信验证页回归：MarkItDown fallback 不覆盖现有 `partial/blocked` 语义。

## P2 — LLM Wiki 增强

### P2.1 Concept / Entity Extractor

MVP 的规则占位已经升级为 P2-Digest core；下一步不是继续泛化为“接 LLM”，而是把已生成的 candidates 纳入结构化生命周期和可审查维护计划。

Status: P2-Digest core implemented. Source pages, local Markdown, and text inputs can now run an LLM-first digest pass through a provider-neutral OpenAI-compatible model API, falling back to a null/skipped provider when no key is configured. DeepSeek V4 Pro remains the default cost-effective profile, but `DIGEST_PROVIDER=openai-compatible` plus `MODEL_PROVIDER`, `MODEL_API_KEY(_FILE)`, `MODEL_BASE_URL`, and `MODEL_NAME` can target OpenRouter, OpenAI-compatible gateways, vLLM/Ollama proxies, or future managed-member credentials. The digest pass writes source-page summary, key points, low-confidence concept/entity candidates, evidence anchors, related questions, limitations, confidence notes, and digest provenance frontmatter without modifying Raw. Legacy DeepSeek keys (`DEEPSEEK_API_KEY`, `DEEPSEEK_API_KEY_FILE`, then `~/.config/wechat-LLM-wiki/secrets/deepseek.api_key`) remain supported.

First-principles decision: P2.1 is not "let the LLM rewrite the Wiki." It is a candidate lifecycle:

```text
LLM proposes -> rules validate -> planner emits dry-run plan -> safe creates may apply
-> merge/rename/dedup/confidence promotion require user confirmation
```

#### P2.1a Structured Digest Candidates

Status: implemented. Digest success now writes source-page frontmatter `digest_candidates` as machine-readable review items with candidate ids, kind, evidence anchors, confidence, exact existing-page slug match, provisional action, review status, model/content hash provenance, and personal-writing `external_fact_support: false`. Skipped/no-provider runs keep the source page valid with an empty candidate list.

Persist digest candidates as machine-readable data, not only rendered Markdown sections.

Fields:

- candidate id
- kind: `concept | entity`
- name
- description
- evidence anchor ids
- confidence
- matched existing page slug, if any
- proposed action
- review status: `candidate | accepted | rejected | merged`
- generated_by/model/content_sha256 provenance

Tests:

- source page digest writes structured candidate data.
- invalid evidence anchor removes or downgrades candidate.
- personal-writing candidates are review-only and do not count as external fact support.
- no provider -> skipped, source page remains valid.

#### P2.1b ConceptEntityPlanner

Status: implemented. `ConceptEntityPlanner` reads source `digest_candidates`, existing concept/entity frontmatter and aliases, and emits a dry-run plan. Exact slug/title/alias matches become update actions, near duplicates become `needs_user_merge` with `requires_confirmation: true`, and generic or evidence-free candidates are skipped.

Read source candidates plus existing concept/entity metadata and emit a dry-run plan.

Actions:

- `create_concept`
- `update_concept`
- `create_entity`
- `update_entity`
- `skip`
- `needs_user_merge`

Tests:

- new candidate -> create plan.
- alias or exact slug match -> update plan.
- near duplicate -> needs_user_merge, not automatic merge.
- low evidence / generic term -> skip.

#### P2.1c Safe Low-confidence Creates

Status: implemented. `scripts/wiki_candidates.py apply-safe-creates <source>` is the opt-in command. It applies only non-confirmation `create_concept` / `create_entity` actions, creates low-confidence candidate pages with source provenance and evidence anchors, updates the index, appends the log, and runs lint gates before and after the write.

Add an opt-in command/API to apply safe creates only.

Rules:

- new pages start `confidence: low`.
- source provenance and evidence anchors are required.
- generated pages include review status.
- `wiki_lint` must pass.

#### P2.1d Merge / Rename / Dedup Plan-only

Status: implemented for the P2.1 lifecycle boundary. Near duplicate candidates are emitted as `needs_user_merge` plan actions and are never applied by safe-create. Merge, rename, deduplication, and confidence promotion remain plan-only until explicit user confirmation.

Concept/entity merge, rename, deduplication, and confidence promotion must output a plan and wait for user confirmation, matching `AGENTS.md`.

#### P2.1e Wiki-first Query Helper

Status: implemented. `scripts/wiki_query.py "<query>"` reads `wiki/index.md`, locates related wiki pages, grounds the answer in `wiki/sources/`, includes Confidence Notes, persists the answer under `knowledge-base/outputs/`, and appends `wiki/log.md`.

Implement the query rule as code:

1. Read `wiki/index.md`.
2. Locate relevant source/concept/entity/synthesis pages.
3. Ground core claims in `wiki/sources/` and RawPackage evidence.
4. Include Confidence Notes.
5. Persist high-value answers to `knowledge-base/outputs/` and append `wiki/log.md`.

### P2.2 QUESTIONS 匹配

Status: implemented. `QuestionMatcher` reads `wiki/QUESTIONS.md` open questions, performs deterministic keyword overlap against source pages, writes `questions_checked_at` and `question_matches` to source frontmatter, and exposes `scripts/wiki_questions.py check|check-all`. Ingest runs this check after digest and before sync.

读取 QUESTIONS，基于关键词/LLM 判断新 source 是否相关。

### P2.3 Lint

实现 `scripts/wiki_lint.py`。

### P2.4 Reflect

实现 `scripts/wiki_reflect.py`，先生成 scaffold 报告。

### P2.5 Long-document Structure Integration

Borrow the PageIndex-style idea of long-document trees, but place it under document ingest / AI provider work rather than inside the concept planner.

实现：

- `document_tree.json` artifact for long PDFs/reports after RawPackage archival and local conversion.
- node id、heading、page range、node summary、evidence pointer。
- source page links to tree artifact.
- digest/planner/query may consume the tree when available.

边界：

- 不替代 RawPackage。
- 不让 PageIndex/MarkItDown/其它 converter 直接抓外部 URL。
- PageIndex Cloud、云 OCR、远程 parser 默认关闭，必须显式配置。

## P3 — 微信入口

### P3.1 公众号 webhook

- 校验签名。
- 接收文本/链接消息。
- 提交到 items。

### P3.2 文件传输助手 RPA

只做独立模块，不影响主线。

## P4 — 小红书、抖音、媒体转写

### P4.1 小红书 adapter

优先 raw 归档，解析失败保留失败原因。

### P4.2 抖音 adapter

优先 raw 归档，转写后续增强。

### P4.3 Transcriber

支持 faster-whisper 或 FunASR。

## P5 — Web UI

- 收件箱。
- 任务状态。
- source preview。
- 失败重试。
- 手工修正 metadata。

## P-Sync — 同步层模块化（架构重构，设计见 docs/SYNC_LAYER_REDESIGN.md）

把硬编码的 WeKnora 同步重构为可插拔的多 sink 发布层。

### P-Sync.1 接口与迁移

Status: MVP implemented. `backend/app/sync/` now provides base/dispatcher/registry/state plus an optional WeKnora sink. `SYNC_SINKS` defaults to empty, so the MVP completes local Raw/Wiki ingest with `sync_status: skipped` and no external WeKnora call. `processor` now calls `SyncDispatcher`; items/source pages carry generic `sync_status` / `sync_targets`, while legacy `weknora_*` fields remain for compatibility during this migration. `.sync/<slug>.json` stores sink-level results and external IDs.

Remaining migration work: fully remove legacy WeKnora-specific item/frontmatter fields after compatibility review, add explicit migration tests for older SQLite files, and then add more sinks without changing processor.

### P-Sync.2 飞书 sink

实现 `feishu_bitable`：tenant_access_token 缓存、多维表格 record upsert 幂等、字段映射。opt-in 集成测试。

### P-Sync.3 重试与 resync

`scripts/resync.py`，按 sink 级失败重投，依赖 `upsert` 幂等。

### P-Sync.4（可选）Obsidian vault sink

写带 tags / 分类目录 / concept 双链的 `.md` 到指定 vault。

## P-AI — AI 能力接口（LLM / 视觉 / ASR，设计见 docs/AI_CAPABILITY_INTERFACES.md）

把 LLM、视觉/OCR、音频转写抽象为与 sink 同构的可插拔 provider，local-first 默认、远程能力显式开启。

### P-AI.1 provider 骨架

建 `backend/app/ai/`，三个 Protocol + registry + 全 `null` 实现；各调用点降级占位。验收：pytest 全绿，行为同现状。

### P-AI.2 ASR

faster-whisper / FunASR，接 B 站无字幕、抖音、音视频文件（吸收原 P4.3）。

### P-AI.3 LLM 增强

摘要、标签、concept/entity 结构化抽取、QUESTIONS 匹配、Reflect（对接 P2.1/P2.2/P2.4）。

### P-AI.4 视觉 / OCR

本地 OCR 接小红书图文与扫描型 PDF；llm_vision / Azure DI 作为显式开启选项。

## 验收命令

```bash
pytest
python scripts/init_knowledge_base.py --root knowledge-base
python scripts/wiki_lint.py --root knowledge-base
uvicorn app.main:app --reload
```
