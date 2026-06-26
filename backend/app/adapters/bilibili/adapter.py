from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from app.adapters.base import BaseAdapter
from app.models.parsed import ParsedItem, AssetRef

class BilibiliAdapter(BaseAdapter):
    platform = "bilibili"

    def can_handle(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return "bilibili.com" in host or host.endswith("b23.tv")

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        title = "Bilibili URL"
        markdown = (
            f"# {title}\n\n"
            f"Source: {url}\n\n"
            "## Video Metadata\n\n"
            "P0 stub adapter: saved the submitted URL and reserved a transcript slot. "
            "Subtitle/audio parsing is a P1 task.\n"
        )
        return ParsedItem(
            title=title,
            platform=self.platform,
            source_url=url,
            canonical_source=url,
            collected_at=datetime.now(timezone.utc),
            media_type="video",
            text=f"P0 Bilibili stub for {url}",
            markdown=markdown,
            videos=[AssetRef(url=url, alt="Bilibili video page")],
            transcript=None,
            raw_metadata={"adapter_mode": "stub", "transcript_status": "todo"},
            warnings=["P0 stub: subtitles/audio are not fetched yet."],
        )
