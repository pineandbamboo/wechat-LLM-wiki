from urllib.parse import urlparse
from datetime import datetime, timezone
from pathlib import Path
from app.adapters.base import BaseAdapter
from app.models.parsed import AssetRef, ParsedItem

class XiaohongshuAdapter(BaseAdapter):
    platform = "xiaohongshu"

    def can_handle(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return "xiaohongshu.com" in host or "xhslink.com" in host

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        title = "Xiaohongshu URL"
        markdown = (
            f"# {title}\n\n"
            f"Source: {url}\n\n"
            "## Image/Text Metadata\n\n"
            "P0 stub adapter: saved the submitted URL. Rich note/image parsing is a later task.\n"
        )
        return ParsedItem(
            title=title,
            platform=self.platform,
            source_url=url,
            canonical_source=url,
            collected_at=datetime.now(timezone.utc),
            media_type="image_text",
            text=f"P0 Xiaohongshu stub for {url}",
            markdown=markdown,
            images=[AssetRef(url=url, alt="Xiaohongshu note URL")],
            raw_metadata={"adapter_mode": "stub"},
            warnings=["P0 stub: Xiaohongshu content is not fetched yet."],
        )
