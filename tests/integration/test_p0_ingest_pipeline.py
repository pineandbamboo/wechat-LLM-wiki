import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.models.parsed import ParsedItem


class FakeGenericWebAdapter:
    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        (raw_dir / "original.html").write_text(
            "<html><head><title>Fixture Page</title></head><body>Fixture body.</body></html>",
            encoding="utf-8",
        )
        return ParsedItem(
            title="Fixture Page",
            platform="web",
            source_url=url,
            canonical_source=url,
            collected_at=datetime.now(timezone.utc),
            media_type="article",
            text="Fixture body.",
            markdown="# Fixture Page\n\n## Content\n\nFixture body.\n",
        )


class FakeAdapterFactory:
    def get(self, platform):
        return FakeGenericWebAdapter()


def test_p0_ingest_pipeline_via_fastapi(isolated_app):
    kb = isolated_app["knowledge_base"]
    database = isolated_app["database"]
    app.state.adapter_factory = FakeAdapterFactory()

    try:
        with TestClient(app) as client:
            response = client.post(
                "/ingest",
                json={
                    "url": "https://example.test/fixture-page",
                    "note": "integration fixture",
                    "tags": ["integration", "p0"],
                    "source_hint": "web",
                },
            )
            assert response.status_code == 200
            payload = response.json()

            item_id = payload["id"]
            assert item_id
            assert payload["platform"] == "web"
            assert payload["status"] in {"compiled", "synced", "skipped"}
            assert payload["status"] == "synced"
            assert payload["sync_status"] == "skipped"
            assert payload["weknora_sync_status"] == "skipped"

            with sqlite3.connect(database) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            assert row is not None
            assert row["status"] == payload["status"]
            assert row["platform"] == "web"

            raw_package = Path(payload["raw_path"])
            assert raw_package.exists()
            metadata_path = raw_package / "metadata.json"
            assert metadata_path.exists()
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            assert metadata["source_url"] == "https://example.test/fixture-page"
            assert metadata["platform"] == "web"
            assert metadata["raw_sha256"] == payload["raw_sha256"]
            assert metadata["collected_at"]
            assert (raw_package / "content.md").exists()

            source_path = Path(payload["source_page_path"])
            assert source_path.exists()
            assert source_path.parent == kb / "wiki" / "sources"
            source_text = source_path.read_text(encoding="utf-8")
            assert "sync_status: skipped" in source_text
            assert "weknora_sync_status: skipped" in source_text

            log_text = (kb / "wiki" / "log.md").read_text(encoding="utf-8")
            assert f" | ingest | {item_id} | synced | " in log_text

            get_response = client.get(f"/items/{item_id}")
            assert get_response.status_code == 200
            current = get_response.json()
            assert current["id"] == item_id
            assert current["platform"] == "web"
            assert current["error_message"] is None
            assert current["raw_path"] == payload["raw_path"]
            assert current["source_page_path"] == payload["source_page_path"]
            assert current["sync_status"] == "skipped"
            assert current["weknora_sync_status"] == "skipped"
    finally:
        if hasattr(app.state, "adapter_factory"):
            delattr(app.state, "adapter_factory")
