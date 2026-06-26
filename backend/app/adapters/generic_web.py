from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup
from app.adapters.base import BaseAdapter, AdapterError
from app.core.config import settings
from app.models.parsed import ParsedItem

try:
    import trafilatura
except ImportError:  # pragma: no cover - dependency is declared, fallback keeps startup robust.
    trafilatura = None

class GenericWebAdapter(BaseAdapter):
    platform = "web"

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.transport = transport

    def can_handle(self, url: str) -> bool:
        return url.startswith("http://") or url.startswith("https://")

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        headers = {"User-Agent": "wechat-to-llm-wiki/0.2 (+personal archival)"}
        try:
            async with httpx.AsyncClient(
                timeout=settings.request_timeout_seconds,
                follow_redirects=True,
                headers=headers,
                transport=self.transport,
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
        except Exception as exc:
            raise AdapterError(f"Failed to fetch URL: {exc}", retryable=True) from exc

        html = resp.text
        (raw_dir / "original.html").write_text(html, encoding="utf-8")
        final_url = str(resp.url)
        soup = BeautifulSoup(html, "html.parser")
        title = (soup.title.string.strip() if soup.title and soup.title.string else "")
        extracted = trafilatura.extract(html, url=url) if trafilatura else None
        text = extracted or soup.get_text("\n", strip=True)

        raw_metadata = {"status_code": resp.status_code, "headers": dict(resp.headers), "final_url": final_url}
        if _is_wechat_verification_page(url, final_url, html, text):
            title = "微信文章访问受限：需要完成验证"
            markdown = (
                f"# {title}\n\n"
                f"Source: {url}\n\n"
                "## Access Status\n\n"
                "微信公众号返回环境异常/验证页面，系统没有绕过验证，因此未成功解析原文。\n\n"
                "## Verification Page Text\n\n"
                f"{text}\n"
            )
            raw_metadata["access_status"] = "blocked_by_verification"
            raw_metadata["blocked_url"] = final_url
            return ParsedItem(
                title=title,
                platform=self.platform,
                source_url=url,
                canonical_source=url,
                collected_at=datetime.now(timezone.utc),
                media_type="article",
                text=text,
                markdown=markdown,
                raw_metadata=raw_metadata,
                warnings=["微信公众号返回验证或环境异常页面；未绕过验证，原文未成功解析。"],
            )

        title = title or url
        markdown = f"# {title}\n\nSource: {url}\n\n## Content\n\n{text}\n"
        return ParsedItem(
            title=title,
            platform=self.platform,
            source_url=url,
            canonical_source=final_url,
            collected_at=datetime.now(timezone.utc),
            media_type="article",
            text=text,
            markdown=markdown,
            raw_metadata=raw_metadata,
        )


def _is_wechat_verification_page(original_url: str, final_url: str, html: str, text: str) -> bool:
    original_host = urlparse(original_url).netloc.lower()
    final = final_url.lower()
    if "mp.weixin.qq.com" not in original_host and "mp.weixin.qq.com" not in final:
        return False
    signals = [
        "wappoc_appmsgcaptcha" in final,
        "环境异常" in text and "完成验证" in text,
        "weui-msg__title" in html and "环境异常" in html,
    ]
    return any(signals)
