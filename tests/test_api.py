import base64
from pathlib import Path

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
        assert data["sync_status"] == "pending"
        assert data["weknora_sync_status"] == "pending"

        fetched = client.get(f"/items/{data['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["id"] == data["id"]


def test_payload_path_only_item_is_accepted_for_file_ingest(isolated_app, tmp_path):
    payload = tmp_path / "report.pdf"
    payload.write_bytes(b"%PDF-1.7\nfixture")

    with TestClient(app) as client:
        created = client.post(
            "/items",
            json={
                "payload_path": payload.as_posix(),
                "note": "local report",
                "tags": ["pdf"],
                "process_now": False,
            },
        )

    assert created.status_code == 200
    data = created.json()
    assert data["status"] == "received"
    assert data["payload_path"] == payload.as_posix()
    assert data["original_url"] is None


def test_upload_endpoint_stages_file_as_payload_path(isolated_app):
    content = b"%PDF-1.7\nuploaded fixture"

    with TestClient(app) as client:
        created = client.post(
            "/ingest/upload",
            json={
                "filename": "../uploaded report.pdf",
                "content_base64": base64.b64encode(content).decode("ascii"),
                "note": "uploaded report",
                "tags": ["pdf", "upload"],
                "process_now": False,
            },
        )

    assert created.status_code == 200
    data = created.json()
    assert data["status"] == "received"
    assert data["original_url"] is None
    assert data["note"] == "uploaded report"
    assert data["tags"] == ["pdf", "upload"]
    payload_path = Path(data["payload_path"])
    assert payload_path.exists()
    assert payload_path.name.endswith("-uploaded-report.pdf")
    assert payload_path.read_bytes() == content


def test_upload_endpoint_rejects_invalid_base64(isolated_app):
    with TestClient(app) as client:
        created = client.post(
            "/ingest/upload",
            json={
                "filename": "broken.pdf",
                "content_base64": "not base64",
                "process_now": False,
            },
        )

    assert created.status_code == 400
    assert created.json()["detail"] == "Uploaded file content is not valid base64"
