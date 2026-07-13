# AGENTS.md — Codex / LLM 行为契约

本文件是本项目最重要的约束文件。任何 Codex、Claude Code、ChatGPT Agent、后台 LLM worker 在修改本仓库或编译 Wiki 时，都必须遵守这里的规则。

## 0. 系统定位

本项目是“微信收藏入口到 LLM Wiki 的自动摄入层”。它不只是把网页转成 Markdown，也不只是把文本丢进向量库，而是要把原始来源、离线证据、结构化知识、查询输出、矛盾记录、日志和 WeKnora 同步状态全部沉淀下来。

## 1. 三层架构

### Raw 层

路径：`knowledge-base/raw/`

Raw 层归人类所有，LLM 和程序只能追加，不能重写、覆盖或清洗原始文件。

Raw 层包括：

- `raw/wechat-articles/`
- `raw/bilibili/`
- `raw/xiaohongshu/`
- `raw/douyin/`
- `raw/web/`
- `raw/images/`
- `raw/videos/`
- `raw/transcripts/`
- `raw/notes/`
- `raw/personal/`
- `raw/uploads/`
- `raw/documents/`

Raw 层每个 item 必须有一个独立目录，目录名格式：

```text
YYYYMMDD-HHMMSS-<platform>-<slug>-<short_hash>/
```

RawPackage 最少包含：

```text
metadata.json
content.md 或 content.html 或 original.txt
assets/
archive/
```

如果解析失败，也必须保存：

```text
metadata.json
failure.json
```

### Wiki 层

路径：`knowledge-base/wiki/`

Wiki 层由 LLM 完全拥有和维护。人类可以浏览、评论和审阅，但日常不要直接手改大量内容。

Wiki 层包括：

- `wiki/index.md`
- `wiki/log.md`
- `wiki/overview.md`
- `wiki/QUESTIONS.md`
- `wiki/sources/`
- `wiki/concepts/`
- `wiki/entities/`
- `wiki/synthesis/`
- `wiki/templates/`

### Outputs 层

路径：`knowledge-base/outputs/`

所有高价值查询答案、报告、图表、幻灯片、lint 报告、reflect 报告都必须持久化到 Outputs 层。

禁止把重要答案只留在对话中。

### 建设阶段的 Git 边界

当前仓库仍处于工程建设阶段。Raw、Wiki 和 Outputs 产物必须继续在本地磁盘持久化，但默认不纳入 Git；Git 当前只跟踪代码、测试、架构/开发文档、schema 和 `wiki/templates/` 等可复用资产。

- 真实运行产生的 `wiki/sources/`、`wiki/concepts/`、`wiki/entities/`、`wiki/synthesis/`、系统页、同步状态和 `outputs/` 均由 `.gitignore` 排除。
- 开发研究、对抗审查和工程决策报告应写入 `docs/reports/`，不要混入运行时 Outputs。
- 自动化测试必须使用 `tmp_path` 或 `tests/fixtures/` 构造隔离知识库，不得依赖仓库根目录下的真实 `knowledge-base/` 内容。
- 进入内容运营阶段后，再显式评审是否把知识库拆为独立私有仓库或调整版本管理策略。

## 2. 关键原则

### Raw 不可变

任何程序不得修改已存在的 raw 文件。需要更正时，创建新版本目录，并在 `wiki/log.md` 记录。

### 来源完整性

每个 source page 必须记录：

- 原始 URL
- 平台
- 作者 / 发布者
- 发布时间，未知则 null
- 采集时间
- raw_path
- raw_sha256
- canonical_source
- language
- media_type
- parsing_status
- confidence
- weknora_sync_status

### 个人写作不背书

`raw/personal/` 和 `type: personal-writing` 是用户自己的想法，不参与外部事实的 source_count 计数。

个人写作可以写入 concept 页的 `My Position`，但不能用于将事实结论自动晋升为 high confidence。

### AI 输出必须标记

任何 LLM 生成的摘要、合成、概念定义、问答报告，都必须标记为：

```yaml
generated_by: llm
```

并记录所依据的 source 页面。

### 矛盾显式标注

当多个来源对同一概念存在冲突时，必须记录到：

- source 页的 `Limitations`
- concept 页的 `Counter Evidence`
- concept 页的 `Contradictions`
- synthesis 页的 `Counter-evidence`
- outputs 的 `Confidence Notes`

### 高置信不得自动晋升

`confidence: high` 需要满足至少两个条件：

1. 多来源支持，或权威来源支持。
2. 没有明显反证，或反证已被解释。

对用户个人投资、医疗、法律、职业等高风险主题，即使多个来源支持，也默认最多 `medium`，除非用户明确确认。

## 3. INGEST 操作规范

触发方式：

- API 提交 URL。
- 微信入口收到 URL / 文件 / 图片 / 视频。
- CLI 执行 `ingest <path-or-url>`。
- Codex 被要求处理某个 raw 文件。

### 来源类型判断优先级

1. frontmatter 含 `type: personal-writing` -> 个人写作流程。
2. 路径包含 `raw/personal/` -> 个人写作流程。
3. URL domain 为 `mp.weixin.qq.com` -> 微信公众号文章流程。
4. URL domain 包含 `bilibili.com` 或 `b23.tv` -> Bilibili 流程。
5. URL domain 包含 `xiaohongshu.com` 或 `xhslink.com` -> 小红书流程。
6. URL domain 包含 `douyin.com` 或 `iesdouyin.com` -> 抖音流程。
7. 文件为 PDF/DOCX/PPTX/XLSX/EPub/CSV/JSON/XML/ZIP -> 文件/文档流程。
8. URL 指向 PDF/DOCX 等文件 -> 先按 URL 流程下载归档，再进入文件/文档流程。
9. 其他 URL -> 普通网页流程。

### 输入分流原则

router 层只负责把输入分为 URL、文件、文本，不直接解析正文，不调用 LLM，不写 Wiki。

- URL：继续走平台识别和现有 adapter 体系。
- 文件：先保存原始文件到 RawPackage，再由文件 adapter 转 Markdown。
- 文本：进入 note 或 personal 流程。

MarkItDown 只能作为文件 adapter 的内部转换工具，读取 RawPackage 内的本地文件副本或受控 stream。禁止让 MarkItDown 直接抓取外部 URL；即使是 PDF/DOCX URL，也必须先由本项目 HTTP pipeline 下载、归档、记录 headers/status/hash，再把本地副本交给 MarkItDown。

### 外部来源流程

必须按顺序执行：

1. 创建 item record，状态 `received`。
2. 识别平台，状态 `classified`。
3. 创建 RawPackage 目录，状态 `raw_package_created`。
4. 调用 ArchiveBox 或本地 fetch 做原始归档，状态 `archived`。
5. 调用平台 adapter 解析正文/图片/音视频/字幕，状态 `parsed`。
6. 对视频/音频执行转写，状态 `transcribed`。
7. 生成标准 Markdown，状态 `normalized`。
8. 计算 raw package SHA-256，状态 `hashed`。
9. 生成 `wiki/sources/<slug>.md`，状态 `source_compiled`。
10. 提取概念和实体，创建/更新 `wiki/concepts/`、`wiki/entities/`，状态 `wiki_compiled`。
11. 检查 `wiki/QUESTIONS.md`，状态 `questions_checked`。
12. 更新 `wiki/index.md`、`wiki/overview.md`。
13. 写入 `wiki/log.md`。
14. 同步到 WeKnora manual knowledge API，状态 `indexed`。
15. 失败则写入 `failure.json` 和 item error 字段，状态 `failed`。

### 个人写作流程

1. 不生成客观 Summary，不把用户观点伪装成外部事实。
2. 提取核心立场，写入相关 concept 页的 `My Position`。
3. Evolution Log 记录“个人写作确立/修正了用户立场”。
4. 不参与外部 source_count。
5. 若引用了外部链接，创建 outgoing references，但不视为已验证来源。

## 4. QUERY 操作规范

当用户查询知识库时：

1. 优先读取 `wiki/index.md`。
2. 定位 3-8 个最相关页面。
3. 任何核心结论必须追溯到 `wiki/sources/`，不能只引用 concept 页。
4. 输出必须包含 `Confidence Notes`。
5. 高价值答案保存到 `knowledge-base/outputs/<slug>-YYYY-MM-DD.md`。
6. 更新 `wiki/log.md`。

## 5. LINT 操作规范

触发词：`lint`、`检查`、`健康检查`。

必须检查：

1. YAML frontmatter 完整性。
2. Broken wikilinks。
3. Index 一致性。
4. Stub 页面。
5. raw_sha256 完整性。
6. stale 页面。
7. 近重复 concept。
8. 跨语言 aliases 重复。
9. WeKnora 同步状态。
10. assets 断链。
11. QUESTIONS 中长期未被处理的问题。

输出到：

```text
knowledge-base/outputs/lint-YYYY-MM-DD.md
```

## 6. REFLECT 操作规范

触发词：`reflect`、`综合分析`、`发现规律`。

四阶段：

Stage 0：反向检验。生成任何合成结论之前，主动搜索反证。

Stage 1：模式扫描。仅扫描 index 和 source/concept 元数据，识别跨来源模式、内容空白、矛盾对。

Stage 2：深度合成。对有证据支撑的候选主题，写入 `wiki/synthesis/<topic>-synthesis.md`。

Stage 3：Gap Analysis。找出孤立概念、缺少 source 的概念、多来源提及但无独立页面的实体、长期 unanswered questions。

完成后更新 overview、index、log。

## 7. MERGE 操作规范

Concept / entity 去重合并前必须先输出合并方案，并等待用户确认。

合并后：

1. 保留 redirect 页面。
2. 更新所有 wikilinks。
3. 合并 aliases。
4. 合并 Evolution Log。
5. 写入 log。

## 8. 代码修改规范

Codex 修改代码时：

1. 先读 README、AGENTS、docs/ARCHITECTURE、docs/IMPLEMENTATION_PLAN。
2. 不要删除 Raw 层样例。
3. 不要把平台密钥写死。
4. 所有外部 API 用 `.env` 配置。
5. 任何 adapter 失败都要返回结构化错误，不得直接 crash。
6. 任何网络抓取必须设置 timeout、user-agent、重试次数上限。
7. 不要绕过平台权限或登录机制。
8. 不要默认批量抓取，只处理用户主动提交的链接。
9. 测试必须覆盖状态机、slug、hash、source page frontmatter、WeKnora payload。
