from urllib.parse import urlparse
from datetime import datetime, timezone
from pathlib import Path
from app.adapters.base import BaseAdapter
from app.models.parsed import AssetRef, ParsedItem

class DouyinAdapter(BaseAdapter):
    platform = "douyin"

    def can_handle(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return "douyin.com" in host or "iesdouyin.com" in host

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        title = "Douyin URL"
        markdown = (
            f"# {title}\n\n"
            f"Source: {url}\n\n"
            "## Video Metadata\n\n"
            "P0 stub adapter: saved the submitted URL. Video download/transcription is a later task.\n"
        )
        return ParsedItem(
            title=title,
            platform=self.platform,
            source_url=url,
            canonical_source=url,
            collected_at=datetime.now(timezone.utc),
            media_type="video",
            text=f"P0 Douyin stub for {url}",
            markdown=markdown,
            videos=[AssetRef(url=url, alt="Douyin video URL")],
            raw_metadata={"adapter_mode": "stub", "transcript_status": "todo"},
            warnings=["P0 stub: Douyin video/transcript is not fetched yet."],
        )
