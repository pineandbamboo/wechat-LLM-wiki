from __future__ import annotations

from app.clients.weknora import WeKnoraClient
from app.sync.base import SyncResult, WikiDocument


class WeKnoraSink:
    name = "weknora"

    def __init__(self, client: WeKnoraClient | None = None) -> None:
        self.client = client or WeKnoraClient()

    def configured(self) -> bool:
        return self.client.configured()

    async def upsert(self, doc: WikiDocument, prev: SyncResult | None = None) -> SyncResult:
        if not self.configured():
            return SyncResult(sink=self.name, status="skipped", content_hash=doc.content_hash)
        if prev and prev.content_hash == doc.content_hash and prev.status in {"success", "unchanged"}:
            return SyncResult(
                sink=self.name,
                status="unchanged",
                external_id=prev.external_id,
                content_hash=doc.content_hash,
            )
        result = await self.client.create_manual_knowledge(title=doc.title, markdown=doc.markdown)
        return SyncResult(
            sink=self.name,
            status=result.status,
            external_id=result.knowledge_id,
            error=result.error,
            retryable=result.status == "failed",
            content_hash=doc.content_hash,
        )
