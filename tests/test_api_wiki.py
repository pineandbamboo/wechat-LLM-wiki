"""Tests for the wiki browsing API and the item list endpoint."""

from fastapi.testclient import TestClient

from app.main import app


def _write_source_page(root, slug: str, title: str, candidates: list | None = None) -> None:
    import yaml

    sources = root / "wiki" / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    frontmatter = {
        "type": "source",
        "title": title,
        "slug": slug,
        "platform": "web",
        "content_sha256": f"hash-{slug}",
        "digest_status": "skipped",
        "digest_candidates": candidates or [],
        "tags": ["source"],
    }
    body = f"# {title}\n\n## Summary\n\n测试正文。\n"
    text = "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False) + "---\n\n" + body
    (sources / f"{slug}.md").write_text(text, encoding="utf-8")


def test_list_items_endpoint(isolated_app):
    with TestClient(app) as client:
        created = client.post("/api/v1/ingest", json={"text": "hello wiki", "process_now": False})
        assert created.status_code == 200
        resp = client.get("/api/v1/items")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list) and len(data) == 1
        assert data[0]["id"] == created.json()["id"]


def test_wiki_pages_list_and_get(isolated_app):
    _write_source_page(isolated_app["knowledge_base"], "test-page", "测试页面")
    with TestClient(app) as client:
        listing = client.get("/api/v1/wiki/pages", params={"kind": "sources"})
        assert listing.status_code == 200
        pages = listing.json()["pages"]
        assert [p["slug"] for p in pages] == ["test-page"]
        assert pages[0]["title"] == "测试页面"

        page = client.get("/api/v1/wiki/pages/sources/test-page")
        assert page.status_code == 200
        body = page.json()
        assert body["title"] == "测试页面"
        assert "测试正文" in body["body"]
        assert body["frontmatter"]["digest_status"] == "skipped"


def test_wiki_page_unknown_kind_and_missing(isolated_app):
    with TestClient(app) as client:
        assert client.get("/api/v1/wiki/pages", params={"kind": "raw"}).status_code == 404
        assert client.get("/api/v1/wiki/pages/sources/nope").status_code == 404


def test_wiki_page_rejects_path_traversal(isolated_app):
    import pytest
    from fastapi import HTTPException

    from app.api.wiki import _safe_page_path

    secret = isolated_app["knowledge_base"] / "wiki" / "secret.md"
    secret.parent.mkdir(parents=True, exist_ok=True)
    secret.write_text("---\ntitle: secret\n---\nsecret body\n", encoding="utf-8")

    # Guard-level: hostile slugs must raise, never resolve outside wiki/<kind>/.
    for slug in ["../secret", "..", "a/../../secret", ".hidden/../secret", "a\\..\\secret", ""]:
        with pytest.raises(HTTPException) as excinfo:
            _safe_page_path("sources", slug)
        assert excinfo.value.status_code in {400, 404}, slug

    # Endpoint-level: whatever the client sends, the secret never leaks.
    with TestClient(app) as client:
        for raw in ["..%2Fsecret", "..", "a%2F..%2F..%2Fsecret", "%2E%2E%2Fsecret"]:
            resp = client.get(f"/api/v1/wiki/pages/sources/{raw}")
            assert "secret body" not in resp.text, raw


def test_meta_page_missing_is_soft(isolated_app):
    with TestClient(app) as client:
        resp = client.get("/api/v1/wiki/meta/overview")
        assert resp.status_code == 200
        assert resp.json()["missing"] is True
        assert client.get("/api/v1/wiki/meta/nope").status_code == 404


def test_candidates_plan_and_safe_create(isolated_app):
    root = isolated_app["knowledge_base"]
    candidates = [
        {
            "id": "test-page:C1",
            "kind": "concept",
            "name": "测试概念甲",
            "description": "一个测试概念",
            "evidence": ["E1"],
            "confidence": "low",
            "matched_slug": None,
            "proposed_action": "create_concept",
            "review_status": "candidate",
            "generated_by": "llm",
            "model": "test",
            "content_sha256": "hash-test-page",
            "external_fact_support": True,
        }
    ]
    _write_source_page(root, "test-page", "测试页面", candidates=candidates)
    with TestClient(app) as client:
        plan = client.post("/api/v1/wiki/candidates/plan", json={"source_slug": "test-page"})
        assert plan.status_code == 200
        actions = plan.json()["plan"]["actions"]
        assert len(actions) == 1
        assert actions[0]["action"] == "create_concept"

        applied = client.post("/api/v1/wiki/candidates/apply-safe-creates", json={"source_slug": "test-page"})
        assert applied.status_code == 200
        created = applied.json()["created"]
        assert len(created) == 1
        assert (root / "wiki" / "concepts").exists()

        # Idempotent: second apply skips the existing page.
        again = client.post("/api/v1/wiki/candidates/apply-safe-creates", json={"source_slug": "test-page"})
        assert again.status_code == 200
        assert again.json()["created"] == []


def test_ui_served_at_root(isolated_app):
    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        assert "LLM Wiki 控制台" in resp.text
