from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import settings
from app.sync.base import SyncResult, WikiDocument


@dataclass
class SyncState:
    slug: str
    content_hash: str | None
    updated_at: str | None
    sinks: dict[str, SyncResult]


class SyncStateStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or settings.knowledge_base_root
        self.sync_dir = self.root / "wiki" / ".sync"

    def path_for(self, slug: str) -> Path:
        return self.sync_dir / f"{slug}.json"

    def load(self, slug: str) -> SyncState:
        path = self.path_for(slug)
        if not path.exists():
            return SyncState(slug=slug, content_hash=None, updated_at=None, sinks={})
        data = json.loads(path.read_text(encoding="utf-8"))
        sinks = {
            name: SyncResult.from_dict({"sink": name, **(payload or {})})
            for name, payload in (data.get("sinks") or {}).items()
        }
        return SyncState(
            slug=str(data.get("slug") or slug),
            content_hash=data.get("content_hash"),
            updated_at=data.get("updated_at"),
            sinks=sinks,
        )

    def save(self, doc: WikiDocument, results: list[SyncResult]) -> Path:
        self.sync_dir.mkdir(parents=True, exist_ok=True)
        path = self.path_for(doc.slug)
        data = {
            "slug": doc.slug,
            "content_hash": doc.content_hash,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "source_path": doc.source_path.as_posix(),
            "sinks": {result.sink: result.to_dict() for result in results},
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
