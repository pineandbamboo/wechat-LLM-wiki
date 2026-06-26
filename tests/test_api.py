from fastapi.testclient import TestClient

from app.main import app


def test_root_ingest_and_get_item_routes(isolated_app):
    with TestClient(app) as client:
        created = client.post(
            "/ingest",
            json={
                "url": "https://example.com/api-test",
                "note": "api note",
                "tags": ["api"],
                "source_hint": "web",
                "payload_path": "tests/fixtures/wechat_accessible_article.html",
                "process_now": False,
            },
        )
        assert created.status_code == 200
        data = created.json()
        assert data["status"] == "received"
        assert data["source_hint"] == "web"
        assert data["payload_path"] == "tests/fixtures/wechat_accessible_article.html"
        assert data["weknora_sync_status"] == "pending"

        fetched = client.get(f"/items/{data['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["id"] == data["id"]
