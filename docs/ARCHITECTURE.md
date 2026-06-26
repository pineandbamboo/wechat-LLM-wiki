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
│                    Classification Layer                      │
│  url normalization / platform detection / duplicate check     │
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
│  WeChatArticle / Bilibili / Xiaohongshu / Douyin / Web        │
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
│  WeKnora manual knowledge / search / RAG / Wiki Mode          │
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
- weknora_knowledge_id
- error_message
- retry_count
- created_at
- updated_at

### Classification Layer

职责：

1. URL 规范化。
2. 短链展开。
3. 平台识别。
4. 去重检测。
5. source_hint 处理。

### Archive Layer

职责：

1. 创建 RawPackage 目录。
2. 调 ArchiveBox 保存网页。
3. 保存原始响应 HTML。
4. 保存媒体和图片。
5. 保存 metadata.json。
6. 计算目录级 SHA-256。

ArchiveBox 不是强依赖。若未配置 ArchiveBox，系统仍应本地保存 fetched HTML 和 metadata。

### Adapter Layer

每个平台一个 adapter。

Adapter 必须只做“解析与抽取”，不直接写 Wiki，不直接同步 WeKnora。

输出统一 `ParsedItem`。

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
2. 基于 source page 提取概念和实体。
3. 更新 concept/entity pages。
4. 检查 QUESTIONS。
5. 更新 index 和 overview。
6. 写 log。

MVP 中概念/实体提取可以先用规则或空占位，但 source page 必须完整。

### WeKnora Sync

职责：

1. 读取 source page Markdown。
2. 调用 WeKnora manual knowledge API。
3. 写回同步结果。
4. 失败可重试。

WeKnora 同步不应阻塞 Raw 和 Wiki 本地写入。也就是说，即使 WeKnora 失败，本地 Wiki 仍应成功。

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
  -> weknora_synced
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
- weknora_synced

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
  -> classify platform
  -> create raw package
  -> archive URL
  -> adapter.fetch
  -> normalizer.to_markdown
  -> raw package hash
  -> wiki compiler
  -> WeKnora sync
```

### File ingest

```text
API receives file
  -> save to raw/uploads
  -> infer type
  -> parse file
  -> normalize
  -> wiki compiler
  -> WeKnora sync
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
