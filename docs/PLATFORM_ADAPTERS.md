# Platform Adapters

## 1. Adapter Interface

```python
class BaseAdapter:
    platform: str
    def can_handle(self, url: str) -> bool: ...
    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem: ...
```

## 2. Generic Web

MVP 已实现：fetch HTML + trafilatura + BeautifulSoup fallback。

MarkItDown HTML converter 不作为默认网页解析器。普通网页继续优先使用正文抽取方案；MarkItDown 只能作为低优先级 fallback 或离线质量对比工具。

## 3. WeChat Article

已实现：

- 只处理用户主动提交的单篇 `mp.weixin.qq.com/s...` 链接。
- 按 `WECHAT_FETCH_STRATEGIES` 执行可配置 fallback，默认顺序：
  `httpx,playwright_ephemeral,playwright_persistent,chrome_cdp`。
- `httpx` 保存 `original.html`。
- `playwright_ephemeral` 使用临时浏览器 profile、MicroMessenger UA、等待 `#js_content`，并修正图片懒加载 `data-src`。
- `playwright_persistent` 使用 `WECHAT_BROWSER_PROFILE_DIR` 复用用户授权状态。
- `chrome_cdp` 使用 `WECHAT_CDP_URL` 连接已打开的 Chrome，优先读取匹配 URL 的当前页 DOM。
- `payload_path` 可解析用户保存的微信文章 HTML，adapter 会保存 `saved.html` 并走同一 parser。
- 提取标题、公众号名、作者、发布时间、正文 Markdown、图片 URL、正文 hash。
- 验证页、访问受限、正文缺失等情况返回结构化错误或 `partial`/`blocked` 结果。

运行要求：

- `playwright` Python 包在 `backend/requirements.txt` 中声明。
- macOS 默认尝试 `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`。
- 其他环境可设置 `WECHAT_BROWSER_EXECUTABLE_PATH` 或安装 Playwright Chromium。
- 如要使用 CDP fallback，需要手动以 remote debugging 模式启动 Chrome，例如：
  `/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222`

禁止：

- 绕过验证码。
- 使用未授权 cookies。
- 抓取公众号历史文章或批量搜索。

## 4. Bilibili

已实现：

- 解析 bvid 和 b23.tv 短链。
- 通过 Bilibili metadata API 获取标题、UP 主、简介、发布时间、分 P、封面。
- 通过 player API 发现字幕，优先中文，其次英文。
- 下载已有字幕并生成 `transcript.md`。
- 保存 `bilibili-view.json`、player API payload 和字幕 JSON 到 RawPackage `archive/`。
- 当平台明确返回 `need_login_subtitle=true` 时，使用用户显式配置的 cookie 重试同一 API。
- 若 cookie 缺失或已失效，返回结构化 `CredentialError`，写入 `failure.json`，等待用户更新 cookie 后重新处理同一 item。

凭证配置：

- `BILIBILI_COOKIE`：直接提供用户自己的 Bilibili Cookie。
- `BILIBILI_COOKIE_FILE`：从本地文件读取用户自己的 Bilibili Cookie。
- 未设置上述变量时，会尝试读取 `~/.config/wechat-LLM-wiki/secrets/bilibili.cookie`。
- 推荐使用本地文件并设置 `chmod 600`；不要把真实 cookie 写入仓库、Raw/Wiki/Outputs 或提交的 `.env`。
- Cookie 只会随 Bilibili API 请求发送，不会发送给 `b23.tv` 短链解析或字幕 CDN 下载。
- 如果显式配置的 cookie 文件不存在、不可读或为空，adapter 会返回结构化 `CredentialError`，用户更新文件后可重试同一 item。

禁止：

- 写死 cookie/token。
- 使用未授权 cookie。
- 绕过登录、验证码、付费墙或权限限制。

后续增强：

- 没有字幕且不需要登录时下载音频并转写。

## 5. Xiaohongshu

MVP：Generic Web fallback。

后续增强：

- 解析 note id。
- 保存图文。
- 保存图片。
- 识别失败/登录态。

## 6. Douyin

MVP：Generic Web fallback。

后续增强：

- 解析 aweme id。
- 保存标题、作者、封面。
- 音频转写。

## 7. File / Document Adapter

规划：使用 MarkItDownDocumentAdapter 支持 PDF/Office/EPub/CSV/JSON/XML/ZIP 等文件到 Markdown。

职责：

- 只接受 RawPackage 内的本地文件副本或受控 stream。
- 调用 MarkItDown 的窄 API，例如 `convert_local()` 或 `convert_stream()`。
- 把转换结果映射为 `ParsedItem`，补齐 title、platform、source_url、canonical_source、media_type、markdown、text、raw_metadata、warnings。
- 在 `raw_metadata` 记录 converter 名称、converter 版本、输入文件名、文件大小、MIME、content_hash 和转换 warning。
- MarkItDown 缺失、文件不支持、转换为空、文件过大等情况必须返回结构化 `AdapterError`。

禁止：

- 直接调用 MarkItDown `convert(url)` 抓取外部链接。
- 让 MarkItDown 读取未归档到 RawPackage 的任意本地路径。
- 默认启用 Azure Document Intelligence、Azure Content Understanding、LLM OCR/vision、音频转写等远程或付费能力。

URL 文件处理：

- PDF/DOCX 等文件 URL 仍先走本项目 HTTP pipeline。
- 下载、保存 headers/status、计算 hash 后，再把 RawPackage 内的本地副本交给文件 adapter。

## 8. Adapter Error

所有 adapter 错误必须结构化：

```python
raise AdapterError("message", retryable=False, error_type="captcha_required")
```
