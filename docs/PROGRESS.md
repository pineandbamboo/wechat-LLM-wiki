# Project Progress

Last updated: 2026-07-13

2026-07-13 明确建设阶段 Git 边界：真实 `knowledge-base/` 运行产物继续在本地持久化，但不纳入代码仓库版本管理；Git 只跟踪代码、测试、架构/开发文档、schema 与 `wiki/templates/`。现有运行产物从 Git 索引移除但保留本地，开发研究和对抗审查报告迁移到 `docs/reports/`。测试审计确认所有知识库测试均使用 `tmp_path` 或 `tests/fixtures/`，无需迁移测试样例或修改运行时代码。

2026-07-06 深挖 digest v2（响应小岛经济学实测反馈：耗时长、结果杂乱、缺层级、琐碎实体多、多处调用失败）：结构侧——`digest_outline` 层级写入 frontmatter，`/wiki/graph` 据此生成章节中间节点形成「书→章→概念」树形层级，被大纲覆盖的概念不再与书直连；safe-create 共现互链按需求移除；prompt 从全面覆盖改为聚焦提取（每块 ≤6 概念 ≤4 实体，跳过情节性人物/地名/一次性例子）；聚合层丢弃 3 块以上文档中仅出现一次的实体（`DIGEST_ENTITY_MIN_CHUNKS`）。工程侧——provider 失败/坏 JSON/空内容自动重试一次且告警带异常类型（修复空信息 "request failed: "）；`digest_timeout_seconds` 默认 60→120；chunk 并发执行（`DIGEST_CONCURRENCY`=3，约 3 倍提速）；validator 放行中文 tag（修复 9 条 invalid tag 噪声）并修复其重建输出时丢弃 outline 字段导致综合大纲总是退化为回退拼装的 bug。图谱 UI 新增章节方形节点与过滤。全量 144 测试通过。

2026-07-06 完成 P-Deep 长文档深挖 digest（针对"一本书只拆出几个点、无知识骨架"）：超过 `DIGEST_CHUNK_THRESHOLD_CHARS`（默认 12000 字符）的文档改为分块深挖——从 raw 包 content.md 读取**完整全文**（修复 source 页 5 万字符截断导致后半本书从未参与 digest 的问题），按标题感知切块（`DIGEST_CHUNK_CHARS`=6000，`DIGEST_MAX_CHUNKS`=24），逐块 digest（锚点命名空间 E{章}-{段}），候选按 slug 跨块去重合并（记录首次出现块 `group`，每类上限 `DIGEST_MAX_CANDIDATES_PER_KIND`=50），最后一轮文档级综合产出全书摘要与「Structure Outline」章节大纲（概念名严格对齐已提取候选，未证实名称剔除；综合轮失败时确定性回退拼装）。source 页新增 Structure Outline 段（章节→概念 wikilink）；safe-create 页面写入同块共现的 Related Concepts 低置信互链，图谱从星形变网状。模型输出上限提为可配 `DIGEST_MAX_OUTPUT_TOKENS`=6000，prompt 增加全面覆盖要求。成本约 (块数+1) 次模型调用。新增 8 项测试，全量 140 通过。

2026-07-05 完成 P-Graph（Obsidian 适配与关系图，计划见 `docs/OBSIDIAN_GRAPH_PLAN.md`）：digest 候选渲染为 `[[slug|名称]]` 双向 wikilink（matched 链现有页、unmatched 链 safe-create 预期 slug 形成 ghost 节点、personal-writing 保持纯文本不产生知识图边）；safe-create 页 Source Evidence 带标题别名回链并写入 aliases；`scripts/wiki_relink.py` 幂等升级存量页面；新增 `GET /api/v1/wiki/graph` 聚合端点（正文 wikilink + supporting_sources + matched_slug 三源去重，ghost 节点，系统页默认排除）；Web 控制台新增零依赖 canvas 力导向「图谱」页（kind 过滤、搜索高亮、拖拽缩放、点击跳页）。`knowledge-base/wiki/` 可直接作为 Obsidian vault 打开，README 增加使用章节。全量 130 测试通过；live 冒烟验证 ghost→safe-create→双向边闭环。

2026-07-05 完成 MVP Web UI（分支 `claude/quality-hardening`）：FastAPI 直接托管零构建单页控制台（`backend/app/static/index.html`），覆盖摄入控制台（URL/文本提交、状态轮询、结构化错误、失败重试）、Wiki 浏览（sources/concepts/entities/synthesis + index/overview/QUESTIONS/log，轻量 Markdown 渲染与 wikilink 跳转）、digest 候选审阅（plan dry-run 与 safe-create；merge/rename/dedup/confidence promotion 保持 plan-only）。后端新增 `GET /items` 列表与 `/wiki` 只读+安全写 API（slug 校验 + resolve 包含性检查防路径穿越）。新增 7 个 API 测试，全量 124 通过；uvicorn 冒烟覆盖 text ingest → source page → wiki 读取 → plan 全链路。

2026-07-05 完成一轮全库质量加固（分支 `claude/quality-hardening`）：Python 3.10 兼容（`app/compat.py` StrEnum backport）；FastAPI startup 迁移到 lifespan；BaseAdapter 补全 `convert_text`/`convert_local`/`fetch_from_html_path` 接口，未支持操作返回结构化 `unsupported_operation` 错误，processor 移除全部 attr-defined type-ignore 并对 URL 必需路由增加 `missing_url` 早失败；SQLite 连接改为 commit+close（修复长驻服务句柄泄漏），`ItemRepository.update` 字段白名单校验，旧库 ALTER 迁移剥离 SQLite 不支持的约束；wiki/digest/sync 各处对损坏 frontmatter 容错降级；全部静默吞异常路径补 logging。119 测试保持全绿。

## Current Phase

**Phase: P-Sync.1 optional sink MVP implemented / P2.2 QUESTIONS keyword matching implemented / P2.1 candidate lifecycle completed through P2.1e / P2-Digest core completed / P1.3 minimal PDF document ingest completed / P1.2 Bilibili adapter completed / P1.1 WeChat adapter completed / P0 completed.**

P0 最小闭环已经完成并通过测试。P1.1 微信公众号文章 adapter 增强已经完成 fixture-first parser、可配置多策略 fallback 和 Playwright browser fallback。P1.2 Bilibili adapter 已完成 metadata、字幕发现、字幕下载、`transcript.md` 生成、credential-aware retry 和 cookie 作用域加固。P1.3 已跑通本地 PDF 和 PDF URL 的最小文件摄入闭环：输入分流、文件分类、RawPackage 原始文件归档、MarkItDownDocumentAdapter 本地转换、source page 编译和 WeKnora skipped/sync 状态。

2026-06-26 追加架构决策：router 层将输入分流为链接、文件、文本。链接继续走现有 URL pipeline 和平台 adapter；文件先保存到 RawPackage，再用 MarkItDownDocumentAdapter 做本地文件到 Markdown 的转换。MarkItDown 只作为文件 adapter 内部工具，不直接抓取 URL，不写 Wiki，不替代微信/Bilibili/小红书/抖音等平台 adapter。

2026-07-02 完成 P2-Digest core：source page、本地 Markdown 和 API text 可在 source page 落盘后运行 LLM-first digest pass。DeepSeek V4 Pro 通过 OpenAI-compatible API 接入；无 key 时使用 null/skipped provider，不阻断 RawPackage、source page 或 WeKnora skipped/sync。digest 回写 Summary、Key Points、Concepts Extracted、Entities Extracted、Evidence、Related Questions、Limitations 和 Confidence Notes，并写入 `digest_status`、`digest_model`、`digest_content_sha256`、`digest_generated_at`、`digest_warnings` 等 provenance frontmatter。候选 concept/entity 默认仅作为 low-confidence candidate，不自动创建正式高置信页面。

P2-Digest 同时补齐了 Markdown/text 摄入：本地 `.md` / `.txt` 进入 note/personal RawPackage，`type: personal-writing` 会保持个人写作语义；API `text` 字段作为内容输入，`note` 保持用户备注语义。模型 API key 通过通用 `ApiKeyCredentialProvider` 管理：优先支持 provider-neutral 的 `MODEL_API_KEY` / `MODEL_API_KEY_FILE`，也支持 provider-specific 的 `<PROVIDER>_API_KEY` / `<PROVIDER>_API_KEY_FILE` 和默认 secret 文件；DeepSeek legacy 的 `DEEPSEEK_API_KEY`、`DEEPSEEK_API_KEY_FILE`、`~/.config/wechat-LLM-wiki/secrets/deepseek.api_key` 继续兼容。key 文件不允许 group/others 读取。对抗性审查已覆盖 key 脱敏、异常脱敏、本机路径不发送给外部 LLM、Raw 不变性、正式/临时 KB lint、真实 DeepSeek E2E digest。

2026-07-03 泛化 digest model provider：新增 `OpenAICompatibleDigestProvider`，`DeepSeekDigestProvider` 保持为兼容 wrapper。`DIGEST_PROVIDER=openai-compatible` 可配合 `MODEL_PROVIDER`、`MODEL_API_KEY(_FILE)`、`MODEL_BASE_URL`、`MODEL_NAME` 接入任意 OpenAI-compatible 模型 API；provider-specific key 如 `OPENROUTER_API_KEY` 也可被解析。新增默认跳过的合成 live test `RUN_MODEL_LIVE_TEST=1 pytest tests/integration/test_model_live_digest.py`，避免默认测试上传私有 workspace 内容。

2026-07-03 基于 OpenKB / PageIndex 文章完成 P2.1 第一性原理审查，并形成文档决策：借鉴 OpenKB 的 Wiki-first 编译闭环和 PageIndex 的长文档结构化思想，但不照搬框架、不默认云服务、不接受 "No Vector DB" 教条、不允许 LLM 静默批量改写 concept/entity。P2.1 的真实下一步定义为 candidate lifecycle：结构化保存 digest candidates、实现 `ConceptEntityPlanner` dry-run、只允许 opt-in low-confidence safe creates、merge/rename/dedup/confidence promotion 必须 plan-only 等用户确认，并补 wiki-first query helper。决策记录见 `docs/P2_FIRST_PRINCIPLES_REVIEW.md`，文章评估见 `docs/reports/openkb-pageindex-p2-1-evaluation-2026-07-03.md`。

2026-07-03 完成 P2.1a Structured Digest Candidates：digest 成功后会在 source frontmatter 写入 `digest_candidates` 机器可读列表，包含 candidate id、kind、name、description、evidence anchors、low confidence、exact matched slug、provisional action、review status、generated_by/model/content_sha256 provenance，以及 personal-writing 的 `external_fact_support: false`。无 provider/skipped 时保持 source page 有效并写入空候选列表；RawPackage 不变，Markdown 候选列表仍保留为人工阅读视图。

2026-07-03 完成 P2.1b-e candidate lifecycle：新增 `ConceptEntityPlanner` dry-run，能从结构化候选和现有 concept/entity metadata 生成 `create/update/skip/needs_user_merge` 计划；新增 `scripts/wiki_candidates.py plan|apply-safe-creates`，safe-create 只创建 low-confidence candidate 草稿页，写 source provenance/evidence anchors，更新 index/log，并在命令层执行前后 lint gate；near duplicate/merge/rename/dedup/confidence promotion 均保持 plan-only；新增 `WikiQueryHelper` 与 `scripts/wiki_query.py`，按 index -> related pages -> source evidence 生成带 Confidence Notes 的 outputs 报告并写 log。

2026-07-03 完成 P2.1b-e 对抗性审查：临时 KB smoke 覆盖 Raw hash 前后不变、safe-create 不应用 merge/update、near duplicate 输出 `needs_user_merge`、alias update 不创建新页、generic candidate 跳过、query 输出包含 source evidence 与 Confidence Notes。审查报告见 `docs/reports/p2-1b-e-adversarial-review-2026-07-03.md`。

2026-07-03 完成 P2.2 QUESTIONS keyword matching：新增 `QuestionMatcher`，读取 `wiki/QUESTIONS.md` 的 Open Questions，对 source page 做 deterministic keyword overlap，写入 `questions_checked_at` 与 `question_matches` frontmatter，并通过 `scripts/wiki_questions.py check|check-all` 支持手动检查。Ingest pipeline 在 digest 后、sync 前自动执行 question check 并写 log。当前版本只做候选匹配，不自动回答或移动 resolved questions；后续 LLM 判定可在 P-AI.3 增强。

2026-07-03 完成 P-Sync.1 optional sink MVP：新增 `backend/app/sync/` 的 `WikiDocument`、`KnowledgeSink`、`SyncDispatcher`、registry 和 `.sync/<slug>.json` state store。`SYNC_SINKS` 默认空，MVP 不触碰 WeKnora 或其它外部服务；本地 Raw/Wiki 完成后记录 `sync_status: skipped`。WeKnora 降级为 `SYNC_SINKS=weknora` 才启用的可选 sink，processor 不再直接依赖 `WeKnoraSyncService`。items/source page 新增通用 `sync_status` / `sync_detail` / `sync_targets`，legacy `weknora_*` 字段暂时保留兼容；外部 sink id 进入 `.sync` state，不写入 source frontmatter。

## Architecture Design / Migration In Progress

2026-06-26 在 main 基础上新建设计分支，形成同步层和 AI 能力接口的设计文档：

- `docs/SYNC_LAYER_REDESIGN.md`：把硬编码的 WeKnora 同步重构为可插拔多 sink 发布层（WeKnora / 飞书多维表格 / Obsidian vault / 其它检索引擎），定义 `WikiDocument`、`KnowledgeSink`、`SyncDispatcher`、sync-state 文件、items 表与 frontmatter 去 WeKnora 化、幂等 upsert 与重试。动机来自社区做法（一份内容多下游 sink + Obsidian 兼容 + 飞书归档）。
- `docs/AI_CAPABILITY_INTERFACES.md`：梳理全管线对 LLM / 视觉(OCR) / 音频转写(ASR) 的需求落点，设计三类可插拔 provider（local-first 默认、远程显式开启、AI 产物分层标注）。ASR 必需于 B 站无字幕/抖音/音视频文件；OCR 必需于小红书图文与扫描 PDF；LLM 必需于摘要/标签/concept 抽取/Reflect。
- `docs/IMPLEMENTATION_PLAN.md` 新增 P-Sync.1~4 与 P-AI.1~4 阶段；`docs/ARCHITECTURE.md` 的 "WeKnora Sync" 一节泛化为 "Sync / Publish Layer"。

下一步：P-Sync.1 MVP 已按“默认本地-only、WeKnora optional sink”落地；后续再做完整去 WeKnora 化迁移、旧 SQLite 兼容迁移测试、以及飞书/Obsidian 等新 sink。

## P0 Completed

- FastAPI can start.
- `POST /ingest` accepts `url`, optional `note`, `tags`, `source_hint`.
- `GET /items/{item_id}` returns item status, platform, raw path, source page path, error, and WeKnora sync status.
- SQLite persists ingest items.
- P0 state machine is implemented:
  - `received`
  - `identified`
  - `archived`
  - `parsed`
  - `normalized`
  - `compiled`
  - `synced`
  - `failed`
- Platform detection supports:
  - web
  - WeChat article URL
  - Bilibili URL
  - Xiaohongshu URL
  - Douyin URL
- RawPackage writes:
  - `metadata.json`
  - `content.md`
  - `raw_url.txt`
  - `parsed.json`
  - `original.html` when fetched
- RawPackage SHA-256 is calculated and written to metadata.
- WikiCompiler writes `knowledge-base/wiki/sources/<slug>.md`.
- Source page frontmatter includes required P0 fields.
- `knowledge-base/wiki/log.md` is appended on ingest.
- WeKnora is optional:
  - unconfigured -> `weknora_sync_status: skipped`
  - configured path is reserved for manual Markdown sync.
- Integration and contract tests were added.
- Latest verification: `pytest` passed with 15 tests.

## Recent Fix

微信公众号可能返回 `环境异常 / 完成验证` 页面。之前系统会把这个页面当作成功文章正文解析。

This has been fixed:

- WeChat verification pages are detected.
- The original submitted URL remains the source URL.
- The parsed result is marked as blocked/partial through warnings.
- Source pages with adapter warnings use `parsing_status: partial`.
- Regression tests cover this case without accessing real WeChat.

## P1.1 WeChat Adapter Enhancement

Implemented:

- `WeChatArticleAdapter` now validates single-article `mp.weixin.qq.com/s...` URLs.
- Accessible saved WeChat HTML fixtures extract title, account name, author, publish time, body Markdown, image references, and normalized `content_hash`.
- Body extraction focuses on article content selectors such as `#js_content` with fallback selectors.
- Markdown output includes YAML frontmatter for downstream knowledge-base processing.
- Images prefer lazy-load fields such as `data-src`; current behavior keeps original image URLs and records hotlink/expiry warnings.
- Verification/environment-check pages remain `blocked` / `partial` and are not treated as successful article extraction.
- Adapter errors use structured `error_type` values for unsupported URLs, deleted/missing articles, access restrictions, timeout/access failure, and missing body nodes.
- Ingest can detect duplicate source pages by adapter-provided `content_hash` and mark repeated items as `duplicate` without compiling/syncing another source page.
- Live WeChat extraction test is present but skipped by default; set `WECHAT_LIVE_URL` to run manually.
- Playwright browser fallback is enabled by default when direct fetch returns a WeChat verification page.
- Default strategy chain is `httpx,playwright_ephemeral,playwright_persistent,chrome_cdp`.
- Browser fallback uses a MicroMessenger user-agent, waits for `#js_content`, fixes lazy-loaded `data-src` images, then reuses the deterministic parser.
- Persistent profile fallback is available through `WECHAT_BROWSER_PROFILE_DIR`.
- Existing Chrome/CDP fallback is available through `WECHAT_CDP_URL`.
- Saved HTML fallback is available through item `payload_path` and `scripts/parse_wechat_html.py`.
- Verified target URL `https://mp.weixin.qq.com/s/xJNGxcKlLR7g4rjr9KubhQ` on 2026-06-26:
  - title: `本体图谱与知识图谱概念辨析`
  - publisher: `毛工观察室`
  - published_at: `2026-06-14`
  - `parsing_status: success`
  - `content_sha256: 280d36d911e97082f0fd7094cca48d9753364125886055a0249ecbf9efd2d6d6`
  - source page: `knowledge-base/wiki/sources/ben-ti-tu-pu-yu-zhi-shi-tu-pu-gai-nian-bian-xi.md`
- Verified extraction-capable fallback strategies against the same target URL on 2026-06-26:
  - `playwright_ephemeral`: success, same title/hash, Markdown 2699 chars.
  - `playwright_persistent`: success, same title/hash, Markdown 2699 chars.
  - `chrome_cdp`: success, same title/hash, Markdown 2699 chars.
  - `saved_html`: success, same title/hash, Markdown 2699 chars.
  - `httpx`: expected blocked verification page for this URL; retained as the fast first attempt, not counted as a successful extraction strategy.

## Current Limitation

P1.3 当前只验证了 PDF 最小闭环。DOCX/PPTX/XLSX/EPub/CSV/JSON/XML/ZIP 已通过文件分类进入 document 路径，但实际转换能力取决于 MarkItDown 安装和格式支持；复杂 OCR、远程文档理解、超大文件策略和批量上传接口仍未实现。

P1.3 smoke verification on 2026-06-26:

- Installed `markitdown[pdf]` in the project virtualenv.
- Generated a temporary real PDF at `/private/tmp/wechat_llm_wiki_p13_smoke/p13-smoke.pdf`.
- Ran `scripts/ingest_file.py` against temporary root/database under `/private/tmp/wechat_llm_wiki_p13_smoke/`.
- Result: `status: synced`, `platform: pdf`, `media_type: pdf`, `weknora_sync_status: skipped`.
- Source page contained extracted text: `P1.3 Real PDF Smoke Test` and `MarkItDown should extract this text.`
- RawPackage contained `metadata.json`, `content.md`, `parsed.json`, `raw_url.txt`, and archived original PDF.

P1.1 supports publicly accessible WeChat article HTML and can recover many direct-fetch verification failures through Playwright browser rendering. It intentionally does not solve pages that still require manual verification after browser rendering. The system records that condition correctly, does not bypass verification, and does not fetch protected article bodies.

This is intentional and aligned with project rules:

- Do not bypass platform verification.
- Do not hardcode cookies, tokens, or login state.
- Do not do high-risk scraping.
- Do not crawl account history or search WeChat.

## P1.2 Bilibili Adapter

Implemented:

- `bilibili.com` and `b23.tv` URLs resolve to canonical BVID URLs.
- The adapter stores video metadata from Bilibili APIs, including title, UP 主, description, cover, publish date, duration, CID, AID, and page metadata.
- Existing subtitle tracks are discovered through player APIs, with Chinese preferred before English.
- Subtitle JSON is archived and converted to `transcript.md`.
- Raw metadata records subtitle status, selected subtitle, raw files, content hash, and credential usage state.
- Cookie credentials are loaded through the generic `CookieCredentialProvider` from `BILIBILI_COOKIE` or `BILIBILI_COOKIE_FILE`.
- Cookie credentials also support the local default file `~/.config/wechat-LLM-wiki/secrets/bilibili.cookie`; configured missing, unreadable, or empty cookie files fail with structured retryable credential errors.
- Cookie headers are scoped to trusted Bilibili API requests only; b23 short-link resolution and subtitle CDN body downloads do not receive user cookies.
- Subtitle URLs are restricted to known Bilibili subtitle hosts, and all subtitle discovery API failures now fail as retryable `subtitle_list_fetch_failed` instead of being mistaken for videos with no subtitle track.
- When Bilibili returns `need_login_subtitle=true`, missing cookies fail with retryable `credential_required`; configured but insufficient cookies fail with retryable `credential_refresh_required`.
- `failure.json` and item fields expose machine-readable credential details without storing raw cookie values.
- Verified on 2026-06-26 against:
  - `https://b23.tv/9pMdBEa`
  - `https://m.bilibili.com/video/BV1mZjm6dEEG?...`
  - Anonymous requests correctly return `credential_required` instead of being treated as videos with no subtitle track.
- Verified on 2026-06-29 with user-provided `BILIBILI_COOKIE_FILE`:
  - `https://b23.tv/9pMdBEa`: `subtitle_status=success`, `credential_status=used`, Chinese AI subtitle selected, transcript generated.
  - `https://m.bilibili.com/video/BV1mZjm6dEEG?...`: `subtitle_status=success`, `credential_status=used`, Chinese AI subtitle selected, transcript generated.
  - Full temporary ingest pipeline succeeded for both links: item status `synced`, RawPackage contained `transcript.md`, source pages were generated, WeKnora was skipped because the test environment was unconfigured.

## Recommended Next Session

Suggested task:

```text
Harden P2.2 with richer real QUESTIONS samples or start P2.5 long-document structure planning.
Keep Raw immutable, keep merge/rename/dedup plan-only, keep question matches candidate-only, and keep query answers source-grounded.
```

Recommended scope:

- Real-sample P2.2 QUESTIONS matching with non-empty Open Questions.
- Real-sample P2.1 candidate lifecycle smoke on non-temporary source pages.
- Later: document ingest hardening and long-document `document_tree.json` artifacts for PDFs/reports.
- P-Sync.1 WeKnora-compatible sync layer migration after design review.
- Keep live platform tests opt-in.

## Not Started Yet

- Real WeChat entry/webhook.
- Real WeChat login/session handling.
- Non-PDF document real-sample verification and OCR/remote document understanding.
- Bilibili audio transcription for videos without subtitle tracks.
- Xiaohongshu/Douyin rich parsing.
- Full retry queue.
- UI.
