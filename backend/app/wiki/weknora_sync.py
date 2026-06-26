from pathlib import Path
from app.clients.weknora import WeKnoraClient, WeKnoraSyncResult

class WeKnoraSyncService:
    def __init__(self, client: WeKnoraClient | None = None) -> None:
        self.client = client or WeKnoraClient()

    async def sync_source_page(self, path: Path) -> WeKnoraSyncResult:
        markdown = path.read_text(encoding="utf-8")
        title = path.stem
        # Better title extraction is TODO.
        for line in markdown.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        return await self.client.create_manual_knowledge(title=title, markdown=markdown)
