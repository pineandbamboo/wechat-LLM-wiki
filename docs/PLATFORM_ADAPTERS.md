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

## 3. WeChat Article

已实现：

- 只处理用户主动提交的单篇 `mp.weixin.qq.com/s...` 链接。
- 先用普通 HTTP 抓取保存 `original.html`。
- 若普通抓取返回微信验证页，默认启用 Playwright browser fallback。
- browser fallback 使用 MicroMessenger UA、等待 `#js_content`，并修正图片懒加载 `data-src`。
- 提取标题、公众号名、作者、发布时间、正文 Markdown、图片 URL、正文 hash。
- 验证页、访问受限、正文缺失等情况返回结构化错误或 `partial`/`blocked` 结果。

运行要求：

- `playwright` Python 包在 `backend/requirements.txt` 中声明。
- macOS 默认尝试 `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`。
- 其他环境可设置 `WECHAT_BROWSER_EXECUTABLE_PATH` 或安装 Playwright Chromium。

禁止：

- 绕过验证码。
- 使用未授权 cookies。
- 抓取公众号历史文章或批量搜索。

## 4. Bilibili

MVP：fetch 页面。

后续增强：

- 解析 bvid。
- 获取 video metadata。
- 下载已有字幕。
- 没有字幕时下载音频并转写。
- 保存封面图。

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

## 7. Adapter Error

所有 adapter 错误必须结构化：

```python
raise AdapterError("message", retryable=False, error_type="captcha_required")
```
