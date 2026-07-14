from pathlib import Path

import pytest

from app.sync.base import SyncResult, WikiDocument
from app.sync.dispatcher import SyncDispatcher
from app.sync.state import SyncStateStore


class FakeSink:
    name = "fake"

    def __init__(self, *, configured: bool = True, fail: bool = False) -> None:
        self._configured = configured
        self.fail = fail
        self.calls = 0

    def configured(self) -> bool:
        return self._configured

    async def upsert(self, doc: WikiDocument, prev: SyncResult | None = None) -> SyncResult:
        self.calls += 1
        if self.fail:
            raise RuntimeError("fake sink exploded")
        return SyncResult(
            sink=self.name,
            status="success",
            external_id=prev.external_id if prev else "ext-1",
            content_hash=doc.content_hash,
        )


def _doc(tmp_path: Path, content_hash: str = "hash-1") -> WikiDocument:
    path = tmp_path / "knowledge-base" / "wiki" / "sources" / "source-one.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""---
type: source
title: Source One
slug: source-one
platform: web
source_url: https://example.test/source
content_sha256: {content_hash}
---
# Source One

Body.
""",
        encoding="utf-8",
    )
    return WikiDocument.from_source_page(path)


@pytest.mark.asyncio
async def test_sync_dispatcher_no_sinks_is_skipped_and_writes_empty_state(tmp_path):
    root = tmp_path / "knowledge-base"
    doc = _doc(tmp_path)
    dispatcher = SyncDispatcher(state_store=SyncStateStore(root=root))

    outcome = await dispatcher.publish(doc)

    assert outcome.overall == "skipped"
    assert outcome.results == []
    state_path = root / "wiki" / ".sync" / "source-one.json"
    assert state_path.exists()
    assert '"sinks": {}' in state_path.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_sync_dispatcher_records_partial_failure_without_stopping_other_sinks(tmp_path):
    root = tmp_path / "knowledge-base"
    doc = _doc(tmp_path)
    ok = FakeSink()
    failing = FakeSink(fail=True)
    failing.name = "failing"
    dispatcher = SyncDispatcher(sinks=[ok, failing], state_store=SyncStateStore(root=root))

    outcome = await dispatcher.publish(doc)

    assert outcome.overall == "partial"
    assert outcome.result_for("fake").status == "success"
    assert outcome.result_for("failing").status == "failed"
    assert outcome.result_for("failing").retryable is True
    state = SyncStateStore(root=root).load("source-one")
    assert state.sinks["fake"].external_id == "ext-1"
    assert state.sinks["failing"].error == "fake sink exploded"


@pytest.mark.asyncio
async def test_sync_dispatcher_same_content_hash_is_unchanged(tmp_path):
    root = tmp_path / "knowledge-base"
    doc = _doc(tmp_path)
    sink = FakeSink()
    dispatcher = SyncDispatcher(sinks=[sink], state_store=SyncStateStore(root=root))

    first = await dispatcher.publish(doc)
    second = await dispatcher.publish(doc)

    assert first.overall == "success"
    assert second.overall == "unchanged"
    assert second.result_for("fake").external_id == "ext-1"
    assert sink.calls == 1
