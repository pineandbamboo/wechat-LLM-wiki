---
type: research-report
generated_by: llm
created_at: 2026-06-26
topic: bilibili-obsidian-clipper ideas for P1.2
confidence: medium
sources:
  - https://github.com/haixiong1997/Bilibili-Obsidian-Clipper
  - https://github.com/haixiong1997/Bilibili-Obsidian-Clipper/blob/main/README.md
  - https://github.com/haixiong1997/Bilibili-Obsidian-Clipper/blob/main/extension/content.js
  - https://github.com/haixiong1997/Bilibili-Obsidian-Clipper/blob/main/extension/background.js
  - docs/IMPLEMENTATION_PLAN.md
  - docs/PLATFORM_ADAPTERS.md
  - docs/INGEST_WORKFLOW.md
---

# Bilibili Obsidian Clipper 对 P1.2 的借鉴建议

## 结论

`haixiong1997/Bilibili-Obsidian-Clipper` 是一个浏览器扩展，核心路径是：用户打开 B 站视频页后，扩展读取当前 `bvid`/分 P，调用 B 站接口获取视频元数据和字幕轨，下载字幕 JSON，生成 Markdown/SRT/TXT，并可写入 Obsidian Local REST API。

它最值得借鉴的不是 Obsidian 写入或 UI，而是 Bilibili 字幕摄取策略：

- 用 `x/web-interface/view?bvid=...` 获取 `aid`、标题、UP 主、简介、发布时间、封面、总时长和 `pages/cid`。
- 多分 P 时用 `p` 参数、`pages` 和 `cid` 明确当前分 P。
- 字幕列表优先请求 `x/player/wbi/v2?aid=...&cid=...&bvid=...`，失败再回退到 `x/player/v2?...`。
- 字幕轨按中文、英文、其他排序，保留 `id`、`lan`、`lan_doc`、`subtitle_url`。
- 字幕 URL 可能短期失效，所以下载失败后重新获取字幕列表并重试。
- 用视频时长校验字幕，避免多分 P 或页面状态导致字幕串到错误视频。
- 即使没有字幕，也给出清晰状态，而不是把失败伪装成成功。

## 和本项目 P1.2 的关系

当前本项目 P1.2 定义为：

- 解析 `bvid`。
- 获取页面 metadata。
- 字幕占位接口。
- 生成 `transcript.md`。

现有 `backend/app/adapters/bilibili/adapter.py` 还是 P0 stub：只保留 URL、返回 video 类型 `ParsedItem`，没有真实 `bvid`、metadata、字幕或 transcript。主 ingest 链路已经支持 `ParsedItem.transcript`，所以 P1.2 的主要工作可以集中在 Bilibili adapter，不必先改状态机。

## 建议的 P1.2 实现切片

### P1.2a：稳定 ID 和元数据

优先实现无字幕也有价值的路径：

- 解析标准视频 URL 中的 `BV...`，并支持 query 中的 `bvid`。
- 对 `b23.tv` 做受控短链展开：有限 timeout、follow redirects、保存 final URL。
- 调用 `https://api.bilibili.com/x/web-interface/view?bvid=...`。
- 保存原始响应到 `archive/bilibili-view.json`。
- 映射到 `ParsedItem`：
  - `title`: 视频标题。
  - `author`/`publisher`: UP 主。
  - `published_at`: `pubdate`。
  - `media_type`: `video`。
  - `images`: 封面 URL。
  - `videos`: canonical B 站视频 URL。
  - `raw_metadata`: `bvid`、`aid`、`cid`、`page_index`、`page_count`、`page_title`、`duration`、`cover_url`、`transcript_status`。

### P1.2b：字幕发现和 transcript

按 `Bilibili-Obsidian-Clipper` 的思路实现字幕发现，但要转成后端的结构化错误语义：

- 对当前分 P 解析 `cid`。
- 先请求 `x/player/wbi/v2`，失败再请求 `x/player/v2`。
- 保存原始字幕列表响应到 `archive/bilibili-player-v2.json` 或 `archive/bilibili-player-wbi-v2.json`。
- 从 `data.subtitle.subtitles` 取字幕轨。
- 规范化 `subtitle_url`，处理 `//...` 形式。
- 选轨优先级：中文、中文 AI、英文、其他。
- 下载字幕 JSON，保存到 `archive/subtitle-<lang>.json`。
- 生成：
  - `transcript.md`: 带时间戳的字幕全文。
  - 可选 `assets/subtitle.<lang>.srt`: 方便复用。
  - `content.md`: 视频元数据、简介、字幕状态、字幕片段或 transcript 引用。
- 对无字幕视频仍返回成功解析 metadata，但设置 warning：`subtitle track not available; audio transcription not enabled`，并写占位 transcript。

### P1.2c：不要照搬的部分

这些不适合直接进入本项目后端：

- 不直接写 Obsidian Local REST API。本项目长期资产是 `knowledge-base/wiki/` 和 WeKnora，同步由现有 WikiCompiler/Sync 管。
- 不默认复用用户浏览器 cookie。扩展依赖用户已登录页面和 `credentials: include`，后端没有这个上下文；默认应走公开接口，不可用时结构化降级。
- 不引入阅读视图、侧边栏 AI、浏览器 storage cache。这些是扩展体验，不是 P1.2 ingest 必需能力。
- 不绕过登录、验证码、权限或付费内容。无权限时保存 metadata/failure，而不是抓取受限内容。

## 测试建议

按 TDD 拆测试：

- `test_extract_bvid`: 标准 `/video/BV...`、query `bvid`、非法 URL。
- `test_map_video_view_payload`: 用 fixture 验证 title、aid、cid、pages、pubdate、cover。
- `test_pick_current_page`: `?p=2` 时选择对应 `cid`。
- `test_map_subtitle_tracks`: 字幕字段、协议相对 URL、语言标签。
- `test_pick_preferred_subtitle`: 中文优先，其次英文。
- `test_build_transcript_markdown`: 时间戳格式、空字幕占位。
- `test_subtitle_duration_validation`: 避免字幕远超视频时长或过短。
- `test_bilibili_adapter_success_with_mock_transport`: metadata + 字幕全链路，断言 `transcript.md` 可由 RawPackage 写出。
- `test_bilibili_adapter_no_subtitles`: metadata 成功、warnings、`transcript_status=no_subtitle_track`。
- `test_bilibili_api_failure_structured`: B 站错误码、HTTP 失败、超时都转成 `AdapterError`。

Live Bilibili 测试应默认跳过，只通过环境变量提供 URL 后手动运行。

## 风险和置信说明

- 对该扩展自身功能、文件结构和主要 API 编排的置信度高，依据为 GitHub README、manifest、content/background 源码。
- 对 B 站接口长期稳定性的置信度中等。接口字段和权限可能变化，必须 fixture-first，并把 live 测试设为 opt-in。
- 本次没有调用真实 B 站视频接口验证成功率；建议实现时用 `httpx.MockTransport` 先锁定行为，再用一条公开视频做人工 live 验证。
