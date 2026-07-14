from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.sync.base import SyncResult, WikiDocument
from app.sync.dispatcher import SyncDispatcher
from app.sync.sinks.weknora import WeKnoraSink
from app.sync.state import SyncStateStore


def build_sync_dispatcher(root: Path | None = None, sink_names: list[str] | None = None) -> SyncDispatcher:
    names = sink_names if sink_names is not None else _configured_sink_names()
    sinks = [_build_sink(name) for name in names]
    return SyncDispatcher(sinks=sinks, state_store=SyncStateStore(root=root))


def _configured_sink_names() -> list[str]:
    return [name.strip() for name in settings.sync_sinks.split(",") if name.strip()]


def _build_sink(name: str):
    if name == "weknora":
        return WeKnoraSink()
    return UnavailableSink(name=name, reason=f"Unknown sync sink: {name}")


@dataclass
class UnavailableSink:
    name: str
    reason: str

    def configured(self) -> bool:
        return False

    async def upsert(self, doc: WikiDocument, prev: SyncResult | None = None) -> SyncResult:
        return SyncResult(sink=self.name, status="skipped", error=self.reason)
