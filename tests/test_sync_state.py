from pathlib import Path

import yaml

from app.sync.base import SyncResult, WikiDocument
from app.sync.state import SyncStateStore
from app.wiki.compiler import WikiCompiler


def test_sync_state_persists_external_id_outside_source_frontmatter(isolated_app):
    kb = isolated_app["knowledge_base"]
    source_path = kb / "wiki" / "sources" / "state-source.md"
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text(
        """---
type: source
title: State Source
slug: state-source
platform: web
source_url: https://example.test/state
content_sha256: hash-state
sync_status: pending
sync_targets: []
weknora_sync_status: pending
weknora_knowledge_id: null
---
# State Source

Enough source body for this sync-state fixture.
""",
        encoding="utf-8",
    )
    doc = WikiDocument.from_source_page(source_path)
    result = SyncResult(sink="weknora", status="success", external_id="kb-secret-id", content_hash=doc.content_hash)

    store = SyncStateStore(root=kb)
    store.save(doc, [result])
    WikiCompiler(root=kb).update_sync_status(
        source_path,
        "success",
        targets=["weknora"],
        legacy_weknora_status="success",
        legacy_weknora_knowledge_id=None,
    )

    state = store.load("state-source")
    assert state.sinks["weknora"].external_id == "kb-secret-id"
    _, fm_text, _ = source_path.read_text(encoding="utf-8").split("---", 2)
    fm = yaml.safe_load(fm_text)
    assert fm["sync_status"] == "success"
    assert fm["sync_targets"] == ["weknora"]
    assert fm["weknora_knowledge_id"] is None
    assert "kb-secret-id" not in source_path.read_text(encoding="utf-8")
