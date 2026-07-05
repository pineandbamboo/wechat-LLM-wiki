from __future__ import annotations

from datetime import datetime, timezone

from app.sync.base import KnowledgeSink, SyncOutcome, SyncResult, WikiDocument
from app.sync.state import SyncStateStore


class SyncDispatcher:
    def __init__(self, sinks: list[KnowledgeSink] | None = None, state_store: SyncStateStore | None = None) -> None:
        self.sinks = sinks or []
        self.state_store = state_store or SyncStateStore()

    async def publish(self, doc: WikiDocument) -> SyncOutcome:
        state = self.state_store.load(doc.slug)
        results: list[SyncResult] = []
        for sink in self.sinks:
            prev = state.sinks.get(sink.name)
            now = _now()
            if not sink.configured():
                results.append(SyncResult(sink=sink.name, status="skipped", content_hash=doc.content_hash, synced_at=now))
                continue
            if prev and prev.content_hash == doc.content_hash and prev.status in {"success", "unchanged"}:
                results.append(
                    SyncResult(
                        sink=sink.name,
                        status="unchanged",
                        external_id=prev.external_id,
                        content_hash=doc.content_hash,
                        synced_at=now,
                    )
                )
                continue
            try:
                result = await sink.upsert(doc, prev)
            except Exception as exc:
                result = SyncResult(sink=sink.name, status="failed", error=str(exc), retryable=True)
            if result.content_hash is None:
                result.content_hash = doc.content_hash
            if result.synced_at is None:
                result.synced_at = now
            results.append(result)
        outcome = SyncOutcome(results=results)
        self.state_store.save(doc, results)
        return outcome


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
