from __future__ import annotations

import re
from datetime import date, datetime, timezone
from html import unescape
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

import httpx
import yaml
from bs4 import BeautifulSoup
from bs4.element import Comment, NavigableString, Tag
from dateutil import parser as date_parser

from app.adapters.base import AdapterError, BaseAdapter
from app.core.config import settings
from app.models.parsed import AssetRef, ParsedItem
from app.utils.hash import sha256_text


ARTICLE_BODY_SELECTORS = [
    "#js_content",
    "div.rich_media_content",
    "article",
    ".rich_media_area_primary #js_content",
]

WECHAT_BROWSER_USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Mobile/15E148 MicroMessenger/8.0.43"
)

TITLE_SELECTORS = [
    "#activity-name",
    "h1.rich_media_title",
    ".rich_media_title",
]

ACCOUNT_SELECTORS = [
    "#js_name",
    ".rich_media_meta_nickname",
    "[id='profileBt'] strong",
]

AUTHOR_SELECTORS = [
    "#js_author",
    ".rich_media_meta_text.rich_media_meta_nickname",
]

PUBLISH_TIME_SELECTORS = [
    "#publish_time",
    "#js_publish_time",
    ".rich_media_meta_text#publish_time",
]

NOISE_SELECTORS = [
    "script",
    "style",
    "iframe",
    "noscript",
    "svg",
    "form",
    "button",
    "wx-open-launch-app",
    "#js_toobar",
    "#js_article_bottom_bar",
    "#js_pc_qr_code",
    "#js_tags",
    "#js_share_source",
    ".rich_media_tool",
    ".rich_media_extra",
    ".reward_area",
    ".qr_code_pc",
    ".js_related_article",
    ".rich_media_global_msg",
    "[style*='display:none']",
    "[style*='visibility:hidden']",
]

BLOCK_TAGS = {
    "article",
    "blockquote",
    "div",
    "figure",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
    "ul",
}

TERMINAL_FETCH_ERROR_TYPES = {"unsupported_url", "article_not_found"}


class WeChatArticleAdapter(BaseAdapter):
    platform = "wechat_article"

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        enable_browser_fallback: bool | None = None,
        fetch_strategies: list[str] | None = None,
    ) -> None:
        self.transport = transport
        self.enable_browser_fallback = (
            settings.wechat_browser_fallback_enabled if enable_browser_fallback is None else enable_browser_fallback
        )
        self.fetch_strategies = fetch_strategies or _configured_fetch_strategies(self.enable_browser_fallback)

    def can_handle(self, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False
        if parsed.netloc.lower() != "mp.weixin.qq.com":
            return False
        return parsed.path == "/s" or parsed.path.startswith("/s/")

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        if not self.can_handle(url):
            raise AdapterError(
                "Unsupported WeChat article URL. Only single mp.weixin.qq.com/s article links are accepted.",
                retryable=False,
                error_type="unsupported_url",
            )

        attempts: list[dict] = []
        blocked_result: ParsedItem | None = None
        last_error: AdapterError | None = None
        for strategy in self.fetch_strategies:
            try:
                parsed = await self._fetch_with_strategy(strategy, url, raw_dir)
            except AdapterError as exc:
                last_error = exc
                attempts.append({"strategy": strategy, "status": "error", "error_type": exc.error_type, "message": str(exc)})
                if exc.error_type in TERMINAL_FETCH_ERROR_TYPES:
                    raise exc
                continue

            parsed.raw_metadata["fetch_method"] = parsed.raw_metadata.get("fetch_method") or strategy
            if parsed.raw_metadata.get("extraction_status") == "success":
                parsed.raw_metadata["fetch_attempts"] = attempts + [{"strategy": strategy, "status": "success"}]
                return parsed

            attempts.append(
                {
                    "strategy": strategy,
                    "status": parsed.raw_metadata.get("extraction_status", "unknown"),
                    "access_status": parsed.raw_metadata.get("access_status"),
                }
            )
            blocked_result = blocked_result or parsed

        if blocked_result:
            blocked_result.raw_metadata["fetch_attempts"] = attempts
            if last_error:
                blocked_result.warnings.append(f"后续 fallback 失败：{last_error}")
                blocked_result.raw_metadata["last_fallback_error_type"] = last_error.error_type
                blocked_result.raw_metadata["last_fallback_error"] = str(last_error)
            return blocked_result

        if last_error:
            raise last_error
        raise AdapterError(
            "No WeChat fetch strategies are configured.",
            retryable=False,
            error_type="no_fetch_strategy_configured",
        )

    async def _fetch_with_strategy(self, strategy: str, url: str, raw_dir: Path) -> ParsedItem:
        if strategy == "httpx":
            return await self.fetch_with_httpx(url, raw_dir)
        if strategy == "playwright_ephemeral":
            return await self.fetch_with_browser(url, raw_dir)
        if strategy == "playwright_persistent":
            return await self.fetch_with_persistent_browser(url, raw_dir)
        if strategy == "chrome_cdp":
            return await self.fetch_with_cdp(url, raw_dir)
        raise AdapterError(
            f"Unknown WeChat fetch strategy: {strategy}",
            retryable=False,
            error_type="unknown_fetch_strategy",
        )

    async def fetch_with_httpx(self, url: str, raw_dir: Path) -> ParsedItem:
        headers = {
            "User-Agent": "wechat-to-llm-wiki/0.2 (+personal archival; single user-submitted URL)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
        }
        try:
            async with httpx.AsyncClient(
                timeout=settings.request_timeout_seconds,
                follow_redirects=True,
                headers=headers,
                transport=self.transport,
            ) as client:
                resp = await client.get(url)
        except httpx.TimeoutException as exc:
            raise AdapterError(
                f"WeChat article page load timed out after {settings.request_timeout_seconds} seconds.",
                retryable=True,
                error_type="page_load_timeout",
            ) from exc
        except httpx.RequestError as exc:
            raise AdapterError(
                f"Failed to fetch WeChat article: {exc}",
                retryable=True,
                error_type="page_access_failed",
            ) from exc

        html = resp.text
        (raw_dir / "original.html").write_text(html, encoding="utf-8")
        final_url = str(resp.url)
        self._raise_for_bad_status(resp.status_code)
        parsed = self.parse_html(html, source_url=url, final_url=final_url, status_code=resp.status_code, headers=resp.headers)
        parsed.raw_metadata["fetch_method"] = "httpx"
        return parsed

    async def fetch_with_browser(self, url: str, raw_dir: Path) -> ParsedItem:
        return await self._fetch_with_playwright(url, raw_dir, strategy="playwright_ephemeral", output_name="browser.html")

    async def fetch_with_persistent_browser(self, url: str, raw_dir: Path) -> ParsedItem:
        if not settings.wechat_browser_profile_dir:
            raise AdapterError(
                "WECHAT_BROWSER_PROFILE_DIR is not configured.",
                retryable=False,
                error_type="persistent_profile_unconfigured",
            )
        settings.wechat_browser_profile_dir.mkdir(parents=True, exist_ok=True)
        return await self._fetch_with_playwright(
            url,
            raw_dir,
            strategy="playwright_persistent",
            output_name="persistent-browser.html",
            profile_dir=settings.wechat_browser_profile_dir,
        )

    async def fetch_from_html_path(self, url: str, html_path: Path, raw_dir: Path) -> ParsedItem:
        if not self.can_handle(url):
            raise AdapterError(
                "Unsupported WeChat article URL. Only single mp.weixin.qq.com/s article links are accepted.",
                retryable=False,
                error_type="unsupported_url",
            )
        if not html_path.exists() or not html_path.is_file():
            raise AdapterError(
                f"Saved HTML file does not exist: {html_path}",
                retryable=False,
                error_type="saved_html_not_found",
            )
        html = html_path.read_text(encoding="utf-8")
        (raw_dir / "saved.html").write_text(html, encoding="utf-8")
        parsed = self.parse_html(html, source_url=url, final_url=url)
        parsed.raw_metadata["fetch_method"] = "saved_html"
        parsed.raw_metadata["saved_html_path"] = html_path.as_posix()
        return parsed

    async def _fetch_with_playwright(
        self,
        url: str,
        raw_dir: Path,
        *,
        strategy: str,
        output_name: str,
        profile_dir: Path | None = None,
    ) -> ParsedItem:
        if not self.can_handle(url):
            raise AdapterError(
                "Unsupported WeChat article URL. Only single mp.weixin.qq.com/s article links are accepted.",
                retryable=False,
                error_type="unsupported_url",
            )
        try:
            from playwright.async_api import TimeoutError as PlaywrightTimeoutError
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise AdapterError(
                "Playwright is not installed; browser fallback is unavailable.",
                retryable=False,
                error_type="browser_fallback_unavailable",
            ) from exc

        timeout_ms = settings.wechat_browser_timeout_seconds * 1000
        try:
            async with async_playwright() as playwright:
                launch_kwargs = {"headless": settings.wechat_browser_headless}
                executable_path = _browser_executable_path()
                if executable_path:
                    launch_kwargs["executable_path"] = executable_path.as_posix()
                if profile_dir:
                    context = await playwright.chromium.launch_persistent_context(
                        profile_dir.as_posix(),
                        user_agent=WECHAT_BROWSER_USER_AGENT,
                        locale="zh-CN",
                        viewport={"width": 390, "height": 1200},
                        extra_http_headers={
                            "Referer": "https://mp.weixin.qq.com/",
                            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
                        },
                        **launch_kwargs,
                    )
                    try:
                        parsed = await self._parse_playwright_context(context, url, raw_dir, output_name, strategy)
                    finally:
                        await context.close()
                    return parsed

                browser = await playwright.chromium.launch(**launch_kwargs)
                try:
                    context = await browser.new_context(
                        user_agent=WECHAT_BROWSER_USER_AGENT,
                        locale="zh-CN",
                        viewport={"width": 390, "height": 1200},
                        extra_http_headers={
                            "Referer": "https://mp.weixin.qq.com/",
                            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
                        },
                    )
                    return await self._parse_playwright_context(context, url, raw_dir, output_name, strategy)
                finally:
                    await browser.close()
        except PlaywrightTimeoutError as exc:
            raise AdapterError(
                f"WeChat browser fallback timed out after {settings.wechat_browser_timeout_seconds} seconds.",
                retryable=True,
                error_type="browser_page_load_timeout",
            ) from exc
        except AdapterError:
            raise
        except Exception as exc:
            raise AdapterError(
                f"WeChat browser fallback failed: {exc}",
                retryable=False,
                error_type="browser_fallback_failed",
            ) from exc

    async def fetch_with_cdp(self, url: str, raw_dir: Path) -> ParsedItem:
        if not settings.wechat_cdp_url:
            raise AdapterError(
                "WECHAT_CDP_URL is not configured.",
                retryable=False,
                error_type="chrome_cdp_unconfigured",
            )
        try:
            from playwright.async_api import TimeoutError as PlaywrightTimeoutError
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise AdapterError(
                "Playwright is not installed; Chrome CDP fallback is unavailable.",
                retryable=False,
                error_type="browser_fallback_unavailable",
            ) from exc

        try:
            async with async_playwright() as playwright:
                browser = await playwright.chromium.connect_over_cdp(
                    settings.wechat_cdp_url,
                    timeout=settings.wechat_browser_timeout_seconds * 1000,
                )
                context = browser.contexts[0] if browser.contexts else await browser.new_context()
                page = await _find_matching_wechat_page(context.pages, url)
                if page is None:
                    page = await context.new_page()
                    return await self._parse_playwright_page(
                        page,
                        url,
                        raw_dir,
                        "chrome-cdp.html",
                        "chrome_cdp",
                        navigate=True,
                    )
                return await self._parse_playwright_page(
                    page,
                    url,
                    raw_dir,
                    "chrome-cdp.html",
                    "chrome_cdp",
                    navigate=False,
                )
        except PlaywrightTimeoutError as exc:
            raise AdapterError(
                f"WeChat Chrome CDP fallback timed out after {settings.wechat_browser_timeout_seconds} seconds.",
                retryable=True,
                error_type="chrome_cdp_timeout",
            ) from exc
        except AdapterError:
            raise
        except Exception as exc:
            raise AdapterError(
                f"WeChat Chrome CDP fallback failed: {exc}",
                retryable=False,
                error_type="chrome_cdp_failed",
            ) from exc

    async def _parse_playwright_context(
        self,
        context,
        url: str,
        raw_dir: Path,
        output_name: str,
        strategy: str,
    ) -> ParsedItem:
        page = await context.new_page()
        return await self._parse_playwright_page(page, url, raw_dir, output_name, strategy, navigate=True)

    async def _parse_playwright_page(
        self,
        page,
        url: str,
        raw_dir: Path,
        output_name: str,
        strategy: str,
        *,
        navigate: bool,
    ) -> ParsedItem:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError

        response = None
        timeout_ms = settings.wechat_browser_timeout_seconds * 1000
        if navigate:
            response = await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        try:
            await page.wait_for_selector("#js_content", timeout=min(timeout_ms, 10000))
        except PlaywrightTimeoutError:
            pass
        await page.evaluate(
            """() => {
                document.querySelectorAll('img[data-src]').forEach((img) => {
                    const dataSrc = img.getAttribute('data-src');
                    if (dataSrc && (!img.getAttribute('src') || img.getAttribute('src').startsWith('data:'))) {
                        img.setAttribute('src', dataSrc);
                    }
                });
            }"""
        )
        await page.wait_for_timeout(1000)
        html = await page.content()
        final_url = page.url
        (raw_dir / output_name).write_text(html, encoding="utf-8")
        parsed = self.parse_html(
            html,
            source_url=url,
            final_url=final_url,
            status_code=response.status if response else None,
            headers=dict(response.headers) if response else {},
        )
        parsed.raw_metadata["fetch_method"] = strategy
        parsed.raw_metadata["browser_user_agent"] = WECHAT_BROWSER_USER_AGENT
        return parsed

    def parse_html(
        self,
        html: str,
        *,
        source_url: str,
        final_url: str | None = None,
        status_code: int | None = None,
        headers: httpx.Headers | dict | None = None,
    ) -> ParsedItem:
        final_url = final_url or source_url
        soup = BeautifulSoup(html, "html.parser")
        page_text = soup.get_text("\n", strip=True)
        raw_metadata = {
            "status_code": status_code,
            "headers": dict(headers or {}),
            "final_url": final_url,
            "adapter": "wechat_article",
        }

        if _is_wechat_verification_page(source_url, final_url, html, page_text):
            title = "微信文章访问受限：需要完成验证"
            fetched_at = datetime.now(timezone.utc)
            markdown = _frontmatter_markdown(
                {
                    "source_type": "wechat_official_account",
                    "title": title,
                    "account_name": None,
                    "author": None,
                    "publish_time": None,
                    "source_url": source_url,
                    "fetched_at": fetched_at.isoformat(),
                    "content_hash": None,
                    "extraction_status": "blocked",
                    "warnings": ["captcha_or_environment_check_possible"],
                },
                f"# {title}\n\n"
                "## Access Status\n\n"
                "微信公众号返回环境异常/验证页面，系统没有绕过验证，因此未成功解析原文。\n\n"
                "## Verification Page Text\n\n"
                f"{page_text}\n",
            )
            raw_metadata.update(
                {
                    "access_status": "blocked_by_verification",
                    "blocked_url": final_url,
                    "extraction_status": "blocked",
                    "warning_codes": ["captcha_or_environment_check_possible"],
                }
            )
            return ParsedItem(
                title=title,
                platform=self.platform,
                source_url=source_url,
                canonical_source=source_url,
                collected_at=fetched_at,
                media_type="article",
                text=page_text,
                markdown=markdown,
                raw_metadata=raw_metadata,
                warnings=["微信公众号返回验证或环境异常页面；未绕过验证，原文未成功解析。"],
            )

        if _looks_deleted_or_unavailable(page_text):
            raise AdapterError(
                "WeChat article appears to be deleted, expired, or unavailable.",
                retryable=False,
                error_type="article_not_found",
            )
        if _looks_access_restricted(page_text):
            raise AdapterError(
                "WeChat article access is restricted.",
                retryable=False,
                error_type="access_restricted",
            )

        title = _extract_title(soup, source_url)
        account_name = _first_text(soup, ACCOUNT_SELECTORS)
        author = _first_text(soup, AUTHOR_SELECTORS)
        publish_time_text = _first_text(soup, PUBLISH_TIME_SELECTORS) or _meta_content(
            soup, ["article:published_time", "og:article:published_time"]
        )
        published_at = _parse_publish_date(publish_time_text)
        body = _first_node(soup, ARTICLE_BODY_SELECTORS)
        if body is None:
            raise AdapterError(
                "Could not find WeChat article body node.",
                retryable=False,
                error_type="body_extraction_failed",
            )

        _remove_noise(body)
        images = _normalize_images(body)
        body_text = body.get_text("\n", strip=True)
        if not body_text and not images:
            raise AdapterError(
                "WeChat article body was found but no readable content could be extracted.",
                retryable=False,
                error_type="body_extraction_failed",
            )

        body_markdown = _normalize_markdown(_block_markdown(body))
        content_hash = sha256_text(_normalize_for_hash(body_markdown))
        fetched_at = datetime.now(timezone.utc)
        warnings: list[str] = []
        if images:
            warnings.append("图片保留微信公众号原始 URL，可能存在防盗链、过期或权限风险。")

        raw_metadata.update(
            {
                "account_name": account_name,
                "publish_time_text": publish_time_text,
                "content_hash": content_hash,
                "image_count": len(images),
                "image_hotlink_risk": bool(images),
                "extraction_status": "success",
            }
        )
        frontmatter = {
            "source_type": "wechat_official_account",
            "title": title,
            "account_name": account_name,
            "author": author,
            "publish_time": publish_time_text or (published_at.isoformat() if published_at else None),
            "source_url": source_url,
            "fetched_at": fetched_at.isoformat(),
            "content_hash": content_hash,
            "extraction_status": "success",
            "warnings": warnings,
        }
        markdown = _frontmatter_markdown(frontmatter, f"# {title}\n\n{body_markdown}\n")
        return ParsedItem(
            title=title,
            platform=self.platform,
            source_url=source_url,
            canonical_source=final_url,
            author=author,
            publisher=account_name,
            published_at=published_at,
            collected_at=fetched_at,
            language="zh-CN",
            media_type="article",
            text=body_text,
            markdown=markdown,
            images=images,
            raw_metadata=raw_metadata,
            warnings=warnings,
        )

    def _raise_for_bad_status(self, status_code: int) -> None:
        if status_code in {404, 410}:
            raise AdapterError(
                "WeChat article was not found or has been removed.",
                retryable=False,
                error_type="article_not_found",
            )
        if status_code in {401, 403}:
            raise AdapterError(
                "WeChat article access is restricted.",
                retryable=False,
                error_type="access_restricted",
            )
        if status_code >= 400:
            raise AdapterError(
                f"WeChat article request failed with HTTP {status_code}.",
                retryable=status_code >= 500,
                error_type="page_access_failed",
            )


def _browser_executable_path() -> Path | None:
    if settings.wechat_browser_executable_path and settings.wechat_browser_executable_path.exists():
        return settings.wechat_browser_executable_path
    candidates = [
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
        Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _configured_fetch_strategies(enable_browser_fallback: bool) -> list[str]:
    if not enable_browser_fallback:
        return ["httpx"]
    strategies = [part.strip() for part in settings.wechat_fetch_strategies.split(",") if part.strip()]
    return strategies or ["httpx"]


async def _find_matching_wechat_page(pages, source_url: str):
    for page in pages:
        if _wechat_urls_match(page.url, source_url):
            return page
    for page in pages:
        if "mp.weixin.qq.com" not in page.url:
            continue
        try:
            has_body = await page.locator("#js_content").count()
        except Exception:
            has_body = 0
        if has_body:
            return page
    return None


def _wechat_urls_match(candidate_url: str, source_url: str) -> bool:
    candidate = urlparse(candidate_url)
    source = urlparse(source_url)
    if candidate.netloc.lower() != "mp.weixin.qq.com" or source.netloc.lower() != "mp.weixin.qq.com":
        return False
    if candidate.path == source.path:
        return True
    if source.path.startswith("/s/") and candidate.path.startswith("/s/"):
        return source.path.rstrip("/") == candidate.path.rstrip("/")
    return False


def _is_wechat_verification_page(original_url: str, final_url: str, html: str, text: str) -> bool:
    original_host = urlparse(original_url).netloc.lower()
    final = final_url.lower()
    if "mp.weixin.qq.com" not in original_host and "mp.weixin.qq.com" not in final:
        return False
    signals = [
        "wappoc_appmsgcaptcha" in final,
        "环境异常" in text and "完成验证" in text,
        "weui-msg__title" in html and "环境异常" in html,
        "验证码" in text and "完成验证" in text,
    ]
    return any(signals)


def _looks_deleted_or_unavailable(text: str) -> bool:
    signals = [
        "该内容已被发布者删除",
        "此内容已被删除",
        "该网页不存在",
        "此链接已过期",
        "内容不存在",
    ]
    return any(signal in text for signal in signals)


def _looks_access_restricted(text: str) -> bool:
    signals = [
        "此内容因违规无法查看",
        "该内容已被投诉",
        "需要登录后才能继续",
        "无权查看",
        "暂时无法访问",
    ]
    return any(signal in text for signal in signals)


def _extract_title(soup: BeautifulSoup, source_url: str) -> str:
    title = _first_text(soup, TITLE_SELECTORS)
    if not title:
        title = _meta_content(soup, ["og:title", "twitter:title"])
    if not title and soup.title and soup.title.string:
        title = soup.title.string
    title = _clean_text(title or "")
    if title.endswith("- 微信公众平台"):
        title = title[: -len("- 微信公众平台")].strip()
    return title or source_url


def _first_text(soup: BeautifulSoup | Tag, selectors: Iterable[str]) -> str | None:
    for selector in selectors:
        node = soup.select_one(selector)
        if node:
            text = _clean_text(node.get_text(" ", strip=True))
            if text:
                return text
    return None


def _first_node(soup: BeautifulSoup | Tag, selectors: Iterable[str]) -> Tag | None:
    for selector in selectors:
        node = soup.select_one(selector)
        if isinstance(node, Tag):
            return node
    return None


def _meta_content(soup: BeautifulSoup, names: Iterable[str]) -> str | None:
    for name in names:
        node = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if isinstance(node, Tag):
            content = _clean_text(node.get("content", ""))
            if content:
                return content
    return None


def _parse_publish_date(value: str | None) -> date | None:
    if not value:
        return None
    normalized = (
        value.replace("年", "-")
        .replace("月", "-")
        .replace("日", " ")
        .replace("发布于", " ")
        .replace("原创", " ")
    )
    normalized = _clean_text(normalized)
    try:
        return date_parser.parse(normalized, fuzzy=True).date()
    except (ValueError, OverflowError):
        match = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", normalized)
        if not match:
            return None
        year, month, day = (int(part) for part in match.groups())
        return date(year, month, day)


def _remove_noise(root: Tag) -> None:
    for selector in NOISE_SELECTORS:
        for node in root.select(selector):
            node.decompose()
    for comment in root.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()


def _normalize_images(root: Tag) -> list[AssetRef]:
    images: list[AssetRef] = []
    for img in root.find_all("img"):
        if not isinstance(img, Tag):
            continue
        src = _best_image_url(img)
        if not src or src.startswith("data:image/svg"):
            img.decompose()
            continue
        alt = _clean_text(str(img.get("alt") or img.get("aria-label") or ""))
        img["src"] = src
        images.append(AssetRef(url=src, alt=alt or None))
    return images


def _best_image_url(img: Tag) -> str | None:
    for attr in ["data-src", "data-original-src", "data-backsrc", "data-lazyload", "src"]:
        value = img.get(attr)
        if isinstance(value, str) and value.strip():
            return unescape(value.strip())
    return None


def _frontmatter_markdown(frontmatter: dict, body: str) -> str:
    dumped = yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip()
    return f"---\n{dumped}\n---\n\n{body.strip()}\n"


def _block_markdown(node: Tag | NavigableString, list_depth: int = 0) -> str:
    if isinstance(node, NavigableString):
        return _clean_text(str(node))
    if not isinstance(node, Tag):
        return ""

    name = node.name.lower()
    if name in {"script", "style", "iframe", "noscript"}:
        return ""
    if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        level = int(name[1])
        text = _inline_children(node)
        return f"{'#' * level} {text}" if text else ""
    if name == "p":
        return _inline_children(node)
    if name == "br":
        return "\n"
    if name == "img":
        return _inline_markdown(node)
    if name == "blockquote":
        inner = _children_as_blocks(node, list_depth)
        return "\n".join(f"> {line}" if line else ">" for line in inner.splitlines())
    if name in {"ul", "ol"}:
        return _list_markdown(node, ordered=name == "ol", list_depth=list_depth)
    if name == "li":
        return _inline_children(node) or _children_as_blocks(node, list_depth)
    if name == "table":
        return _table_markdown(node)
    if name == "pre":
        return _pre_markdown(node)
    if name == "code":
        return f"`{_clean_text(node.get_text(' ', strip=True))}`"

    block_children = [child for child in node.children if isinstance(child, Tag) and child.name.lower() in BLOCK_TAGS]
    if block_children:
        return _children_as_blocks(node, list_depth)
    return _inline_children(node)


def _children_as_blocks(node: Tag, list_depth: int = 0) -> str:
    pieces: list[str] = []
    for child in node.children:
        piece = _block_markdown(child, list_depth=list_depth)
        if piece:
            pieces.append(piece)
    return "\n\n".join(pieces)


def _inline_children(node: Tag) -> str:
    return _clean_inline("".join(_inline_markdown(child) for child in node.children))


def _inline_markdown(node: Tag | NavigableString) -> str:
    if isinstance(node, NavigableString):
        return unescape(str(node))
    if not isinstance(node, Tag):
        return ""
    name = node.name.lower()
    if name == "br":
        return "\n"
    if name == "img":
        src = _best_image_url(node)
        if not src:
            return ""
        alt = _clean_text(str(node.get("alt") or ""))
        return f"![{alt}]({src})"
    if name == "a":
        label = _inline_children(node) or _clean_text(str(node.get("href") or ""))
        href = _clean_text(str(node.get("href") or ""))
        return f"[{label}]({href})" if href else label
    if name in {"strong", "b"}:
        text = _inline_children(node)
        return f"**{text}**" if text else ""
    if name in {"em", "i"}:
        text = _inline_children(node)
        return f"*{text}*" if text else ""
    if name == "code":
        text = _clean_text(node.get_text(" ", strip=True))
        return f"`{text}`" if text else ""
    if name in BLOCK_TAGS:
        return _block_markdown(node)
    return "".join(_inline_markdown(child) for child in node.children)


def _list_markdown(node: Tag, *, ordered: bool, list_depth: int = 0) -> str:
    lines: list[str] = []
    index = 1
    for li in node.find_all("li", recursive=False):
        content = _children_as_blocks(li, list_depth=list_depth + 1) or _inline_children(li)
        content_lines = [line for line in content.splitlines() if line.strip()]
        if not content_lines:
            continue
        marker = f"{index}." if ordered else "-"
        indent = "  " * list_depth
        lines.append(f"{indent}{marker} {content_lines[0]}")
        for extra in content_lines[1:]:
            lines.append(f"{indent}  {extra}")
        index += 1
    return "\n".join(lines)


def _table_markdown(node: Tag) -> str:
    rows: list[list[str]] = []
    for tr in node.find_all("tr"):
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            continue
        row = [_clean_text(_inline_children(cell)).replace("|", "\\|") for cell in cells]
        rows.append(row)
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    padded = [row + [""] * (width - len(row)) for row in rows]
    header = padded[0]
    separator = ["---"] * width
    body = padded[1:]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


def _pre_markdown(node: Tag) -> str:
    code = node.get_text("\n", strip=False).strip("\n")
    lang = _clean_text(str(node.get("data-lang") or node.get("lang") or ""))
    if not lang:
        classes = node.get("class") or []
        if isinstance(classes, list):
            for cls in classes:
                if str(cls).startswith("language-"):
                    lang = str(cls).removeprefix("language-")
                    break
    fence = "```"
    while fence in code:
        fence += "`"
    return f"{fence}{lang}\n{code}\n{fence}"


def _normalize_markdown(markdown: str) -> str:
    markdown = markdown.replace("\xa0", " ")
    lines = [line.rstrip() for line in markdown.splitlines()]
    normalized_lines: list[str] = []
    blank = False
    for line in lines:
        if not line.strip():
            if not blank:
                normalized_lines.append("")
            blank = True
            continue
        normalized_lines.append(line.strip() if not line.startswith(("  ", "- ", "1. ", "> ")) else line)
        blank = False
    return "\n".join(normalized_lines).strip()


def _normalize_for_hash(markdown: str) -> str:
    lines = [_clean_text(line) for line in markdown.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _clean_inline(text: str) -> str:
    text = unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", unescape(text or "").replace("\xa0", " ")).strip()
