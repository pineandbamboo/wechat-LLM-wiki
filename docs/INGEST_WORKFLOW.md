# Ingest Workflow

## 1. 总流程

```text
receive
  -> route input
  -> classify
  -> deduplicate
  -> raw package
  -> archive
  -> parse
  -> transcribe
  -> normalize
  -> hash
  -> source page
  -> concepts/entities
  -> questions
  -> index/overview/log
  -> optional sync/publish
```

## 2. 详细步骤

### Step 1 Receive

输入可以是：

- URL
- 文本
- 图片
- 文件
- 视频
- 微信 webhook message

创建 item record：

```json
{
  "id": "uuid",
  "original_url": "...",
  "status": "received",
  "note": "用户备注",
  "tags": [],
  "created_at": "..."
}
```

### Step 2 Classify

先做输入分流：

```text
URL -> URL platform classifier
file -> file type classifier
text -> note/personal classifier
```

Router 只做分流，不解析正文、不调用 MarkItDown、不写 Wiki。

使用 `PlatformClassifier`：

```python
platform = classifier.classify(url)
```

平台枚举：

- `wechat_article`
- `bilibili`
- `xiaohongshu`
- `douyin`
- `web`
- `pdf`
- `document`
- `note`
- `personal`

文件类型识别应结合扩展名、MIME 和 magic bytes。PDF/DOCX/PPTX/XLSX/EPub/CSV/JSON/XML/ZIP 等文件进入文件 adapter；视频、音频和图片进入对应媒体流程。

### Step 3 Deduplicate

去重维度：

1. normalized_url 完全相同。
2. canonical_source 相同。
3. content_sha256 相同。
4. Bilibili bvid 相同。
5. 小红书 note_id 相同。
6. 抖音 aweme_id 相同。

重复时：

- 不重新创建 source page。
- 可追加用户 note 和 tags。
- 写 log：`duplicate_detected`。

### Step 4 Raw Package

创建目录：

```text
knowledge-base/raw/<platform>/<YYYYMMDD-HHMMSS-platform-slug-short_hash>/
```

写入 `metadata.json`：

```json
{
  "item_id": "...",
  "original_url": "...",
  "normalized_url": "...",
  "platform": "...",
  "collected_at": "...",
  "status": "raw_package_created",
  "user_note": "...",
  "tags": []
}
```

### Step 5 Archive

若配置 ArchiveBox：

```text
archivebox add <url>
```

否则本地 fetch：

- 保存 `original.html`。
- 保存 response headers。
- 保存 screenshot 占位。

文件输入：

- 保存上传或本地提交的原始文件到 RawPackage。
- 对 PDF/DOCX 等文件 URL，先用项目自己的 HTTP client 下载并保存原始响应，再进入文件 adapter。
- 不允许让文件转换器直接抓取外部 URL。

### Step 6 Parse

调用 adapter：

```python
adapter = adapter_factory.get(platform)
parsed = await adapter.fetch(url, raw_dir)
```

文件 adapter 调用：

```python
parsed = await document_adapter.convert_local(raw_file_path, raw_dir, source_url=source_url)
```

MarkItDown 只能作为文件 adapter 的内部实现，且只读取 RawPackage 内的本地文件副本或受控 stream。

ParsedItem：

```json
{
  "title": "...",
  "text": "...",
  "markdown": "...",
  "author": "...",
  "published_at": "...",
  "images": [],
  "videos": [],
  "audios": [],
  "transcript": null,
  "warnings": []
}
```

### Step 7 Transcribe

视频优先级：

1. 平台字幕。
2. 自动字幕。
3. 音频下载 + Whisper/FunASR 转写。
4. 无法转写时保留占位。

转写输出：

- `raw/transcripts/<item_id>.srt`
- `raw/transcripts/<item_id>.md`

### Step 8 Normalize

生成标准 Markdown：

```markdown
---
type: raw-normalized
platform: bilibili
source_url: ...
collected_at: ...
---

# 标题

## Metadata

## Content

## Transcript

## Assets
```

### Step 9 Hash

计算：

- `raw_sha256`：整个 raw package 的稳定 hash。
- `content_sha256`：标准 Markdown 正文 hash。

### Step 10 Source Page

写入：

```text
knowledge-base/wiki/sources/<slug>.md
```

### Step 11 Concepts / Entities

P2-Digest core：source page 落盘后可运行 LLM-first digest，生成 review-only 的 concept/entity candidates、evidence anchors、related questions、limitations 和 confidence notes。无 provider 时记录 skipped，不阻断 ingest。

下一步不是静默改写 Wiki，而是 candidate lifecycle：

```text
LLM proposes -> rules validate -> planner emits dry-run plan -> safe creates may apply
-> merge/rename/dedup/confidence promotion require user confirmation
```

概念抽取要求：

- 不要过度抽象。
- 每篇 source 最多 5-10 个概念。
- 同义概念先检查 aliases。
- 新概念 confidence 默认 low。
- 每个 candidate 必须有 evidence anchor。
- 个人写作的 candidate 只作 review-only，不参与外部 fact support。

实体抽取要求：

- 人物、机构、工具、论文、产品。
- 避免把普通词当实体。
- 只有对当前 source 足够核心，或未来大概率复用的实体，才进入 create/update plan。

Planner 输出：

- `create_concept`
- `update_concept`
- `create_entity`
- `update_entity`
- `skip`
- `needs_user_merge`

低风险新页面可以 opt-in 创建为 low-confidence 草稿；合并、改名、去重必须等待用户确认。

### Step 12 Questions

读取 `wiki/QUESTIONS.md`，判断新 source 是否可能回答开放问题。

MVP：关键词匹配。

后续：LLM 判断。

### Step 13 Index / Overview / Log

更新：

- `wiki/index.md`
- `wiki/overview.md`
- `wiki/log.md`

### Step 14 Optional Sync / Publish

把 source page 发布到已配置的 sink。MVP 默认不启用任何外部 sink，记录 `sync_status: skipped`，本地 Raw/Wiki 流程仍视为完成。

WeKnora 是可选 sink：只有 `SYNC_SINKS=weknora` 且 WeKnora 配置完整时才会调用。

建议发布内容：source page 完整 Markdown，而不是 raw HTML。

失败不回滚本地 Wiki。

## 3. 失败策略

失败时：

1. item status = failed。
2. 写 `failure.json`。
3. 写 `wiki/log.md`。
4. 如果 raw package 已创建，保留。
5. 可重试任务递增 retry_count。

## 4. 平台特殊说明

### 微信公众号

挑战：验证码、登录态、图片防盗链、正文 HTML 噪声。

策略：

- 只处理用户主动提交的单篇 `mp.weixin.qq.com/s...` 文章链接。
- 不抓取公众号历史文章，不做搜索，不做批量采集。
- 使用有限超时和普通请求头抓取页面，不写死 cookie/token，不绕过登录、验证码、付费墙或权限限制。
- 当普通抓取返回微信验证页时，按 `WECHAT_FETCH_STRATEGIES` 继续 fallback。默认顺序为 `httpx,playwright_ephemeral,playwright_persistent,chrome_cdp`。
- `playwright_ephemeral` 使用微信内置浏览器 UA 渲染单篇文章、等待 `#js_content`，并把懒加载图片的 `data-src` 复制到 `src` 后再解析。
- `playwright_persistent` 通过 `WECHAT_BROWSER_PROFILE_DIR` 复用持久浏览器 profile，适合用户完成一次验证后继续提取。
- `chrome_cdp` 通过 `WECHAT_CDP_URL` 连接已打开的 Chrome，优先读取匹配 URL 的当前页 DOM。
- `payload_path` 可作为人工兜底：用户保存可见文章 HTML 后，API/processor 直接解析该 HTML。
- 浏览器 fallback 优先使用配置项 `WECHAT_BROWSER_EXECUTABLE_PATH`，未配置时会尝试 macOS 系统 Chrome；其他环境可安装 Playwright Chromium。
- 浏览器 fallback 不是验证码破解。如果浏览器仍停留在验证页，结果继续标记为 `blocked` / `partial`，并记录 warning。
- 优先从 `#activity-name`、`#js_name`、`#js_author`、`#publish_time`、`#js_content` 提取标题、公众号名称、作者、发布时间和正文，同时保留选择器 fallback。
- 正文只抽取文章区域，清理 script/style/iframe/交互区/推荐区等非正文噪声，并转换为带 YAML frontmatter 的 Markdown。
- 图片优先使用 `data-src` / `data-original-src` 等懒加载字段；当前 P1.1 保留原始图片 URL，并在 metadata/warnings 标记防盗链、过期或权限风险。
- 对正文 Markdown 归一化后生成 `content_hash`，source page 的 `content_sha256` 优先使用该值；若已存在相同 hash 的 source page，ingest 标记为 `duplicate` 并跳过重复编译/同步。
- 验证码、环境异常、访问受限、已删除、超时、正文节点缺失等情况必须返回结构化错误或 partial/blocked 结果。
- 验证页不视为成功文章：保存原始 HTML，parsed result 标记 `extraction_status=blocked`，source page 通过 warning 呈现为 `parsing_status: partial`。

### Bilibili

策略：

- 解析 bvid。
- 获取标题、UP 主、简介、封面。
- 优先字幕。
- 缺字幕时转写。

### 小红书

策略：

- 优先保存链接、图片、正文。
- 解析失败仍保存 URL 和 screenshot。
- 不做批量账号抓取。

### 抖音

策略：

- 优先保存链接、标题、作者、封面。
- 下载失败时保存失败原因。
- 转写是增强能力，不是 MVP 强依赖。

### 文件 / 文档

策略：

- Router 层把文件和链接分流；文件进入文件类型识别，链接继续走 URL 平台识别。
- PDF/Office/EPub/CSV/JSON/XML/ZIP 等本地文件优先用 MarkItDownDocumentAdapter 转 Markdown。
- PDF/DOCX 等文件 URL 必须先由项目 HTTP pipeline 下载、归档、记录 headers/status，再把本地副本交给 MarkItDown。
- 默认只启用本地开源转换能力；Azure Document Intelligence、Azure Content Understanding、LLM OCR/vision、音频转写等能力必须显式配置。
- 转换结果必须写入 `parsed.json`、`content.md`，并在 `raw_metadata` 记录 converter 名称、版本、输入文件名、MIME、文件大小和转换 warning。
- 转换失败必须返回结构化错误，写入 `failure.json`，不得直接 crash。
