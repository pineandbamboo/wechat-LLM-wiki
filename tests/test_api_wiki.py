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


def _write_concept_page(root, slug: str, title: str, source_slug: str) -> None:
    concepts = root / "wiki" / "concepts"
    concepts.mkdir(parents=True, exist_ok=True)
    (concepts / f"{slug}.md").write_text(
        f"""---
type: concept
title: {title}
slug: {slug}
confidence: low
review_status: candidate
supporting_sources:
- source_slug: {source_slug}
  candidate_id: {source_slug}:C1
---
# {title}

## Source Evidence

- Source: [[{source_slug}|来源标题]]
""",
        encoding="utf-8",
    )


def test_wiki_graph_nodes_edges_and_ghosts(isolated_app):
    root = isolated_app["knowledge_base"]
    _write_source_page(root, "src-a", "文章A")
    _write_concept_page(root, "concept-x", "概念X", "src-a")
    # source 正文链接一个已存在概念 + 一个未创建的 ghost 目标
    source_path = root / "wiki" / "sources" / "src-a.md"
    text = source_path.read_text(encoding="utf-8")
    source_path.write_text(
        text + "\n## Concepts Extracted\n\n- [[concept-x|概念X]]\n- [[wei-lai-gai-nian|未来概念]]\n",
        encoding="utf-8",
    )
    # 系统页默认排除
    (root / "wiki" / "sources" / "sys.md").write_text(
        "---\ntype: source\ntitle: sys\nslug: sys\ngraph-excluded: true\n---\n# sys\n", encoding="utf-8"
    )
    with TestClient(app) as client:
        graph = client.get("/api/v1/wiki/graph").json()
        ids = {n["id"] for n in graph["nodes"]}
        assert "sources/src-a" in ids
        assert "concepts/concept-x" in ids
        assert "ghost/wei-lai-gai-nian" in ids
        assert "sources/sys" not in ids
        ghost = next(n for n in graph["nodes"] if n["id"] == "ghost/wei-lai-gai-nian")
        assert ghost["ghost"] is True
        edge_pairs = {(e["source"], e["target"]) for e in graph["edges"]}
        # 双向：source→concept（正文链接）与 concept→source（supporting_sources + 正文链接）
        assert ("sources/src-a", "concepts/concept-x") in edge_pairs
        assert ("concepts/concept-x", "sources/src-a") in edge_pairs
        assert ("sources/src-a", "ghost/wei-lai-gai-nian") in edge_pairs

        with_system = client.get("/api/v1/wiki/graph", params={"include_system": True}).json()
        assert "sources/sys" in {n["id"] for n in with_system["nodes"]}


def test_wiki_graph_renders_chapter_hierarchy(isolated_app):
    root = isolated_app["knowledge_base"]
    _write_concept_page(root, "zi-ben", "资本", "book-a")
    sources = root / "wiki" / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    (sources / "book-a.md").write_text(
        """---
type: source
title: 书A
slug: book-a
digest_outline:
- title: 第一章
  concepts:
  - name: 资本
    slug: zi-ben
- title: 第二章
  concepts:
  - name: 未建概念
    slug: wei-jian
---
# 书A

## Concepts Extracted

- [[zi-ben|资本]]
- [[you-li-gai-nian|游离概念]]
""",
        encoding="utf-8",
    )
    with TestClient(app) as client:
        graph = client.get("/api/v1/wiki/graph").json()
        ids = {n["id"] for n in graph["nodes"]}
        edges = {(e["source"], e["target"]) for e in graph["edges"]}
        # 章节中间层存在
        assert "chapter/book-a/1" in ids and "chapter/book-a/2" in ids
        assert ("sources/book-a", "chapter/book-a/1") in edges
        assert ("chapter/book-a/1", "concepts/zi-ben") in edges
        # 大纲覆盖的概念不再与书直连（树形而非星形）
        assert ("sources/book-a", "concepts/zi-ben") not in edges
        # 未被大纲覆盖的正文链接仍直连
        assert ("sources/book-a", "ghost/you-li-gai-nian") in edges
        # 大纲里未创建的概念成为章节下的 ghost
        assert ("chapter/book-a/2", "ghost/wei-jian") in edges
        chapter = next(n for n in graph["nodes"] if n["id"] == "chapter/book-a/1")
        assert chapter["kind"] == "chapter" and chapter["title"] == "第一章"


def test_wiki_graph_ignores_links_in_extracted_content(isolated_app):
    root = isolated_app["knowledge_base"]
    sources = root / "wiki" / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    (sources / "raw-link.md").write_text(
        """---
type: source
title: 原文含链接
slug: raw-link
---
# 原文含链接

## Extracted Content

原文里出现了 [[fake-target]] 字样，不应产生边。

## Concepts Extracted

- 暂无。
""",
        encoding="utf-8",
    )
    with TestClient(app) as client:
        graph = client.get("/api/v1/wiki/graph").json()
        assert "ghost/fake-target" not in {n["id"] for n in graph["nodes"]}
        assert graph["edges"] == []


def test_delete_item_removes_record_only(isolated_app):
    with TestClient(app) as client:
        created = client.post("/api/v1/ingest", json={"text": "to be deleted", "process_now": False}).json()
        assert client.delete(f"/api/v1/items/{created['id']}").status_code == 200
        assert client.get(f"/api/v1/items/{created['id']}").status_code == 404
        assert client.get("/api/v1/items").json() == []
        assert client.delete("/api/v1/items/no-such-id").status_code == 404


def test_digest_rerun_endpoint(isolated_app):
    from app.digest.models import DigestCandidate, DigestEvidencePoint, DigestOutput, DigestProviderResult
    from app.digest.service import DigestService

    class FakeProvider:
        name = "fake"
        model = "fake-model"

        def configured(self):
            return True

        async def digest(self, digest_input):
            return DigestProviderResult(
                status="success",
                model=self.model,
                output=DigestOutput(
                    summary="重跑摘要",
                    key_points=[DigestEvidencePoint(text="P", evidence=["E1"])],
                    tags=["rerun"],
                    concept_candidates=[DigestCandidate(name="重跑概念", evidence=["E1"])],
                    entity_candidates=[],
                    related_questions=[], limitations=[], confidence_notes=[],
                ),
            )

    root = isolated_app["knowledge_base"]
    _write_source_page(root, "rerun-me", "重跑目标")
    # 补一个 Extracted Content 段，保证 digest 有 evidence anchor 可引用
    path = root / "wiki" / "sources" / "rerun-me.md"
    path.write_text(path.read_text(encoding="utf-8") + "\n## Extracted Content\n\n证据段落。\n", encoding="utf-8")

    app.state.digest_service_factory = lambda: DigestService(provider=FakeProvider())
    try:
        with TestClient(app) as client:
            res = client.post("/api/v1/wiki/digest/rerun", json={"source_slug": "rerun-me"})
            assert res.status_code == 200
            assert res.json()["status"] == "success"
            page = client.get("/api/v1/wiki/pages/sources/rerun-me").json()
            assert page["frontmatter"]["digest_status"] == "success"
            assert len(page["frontmatter"]["digest_candidates"]) == 1
            assert "重跑摘要" in page["body"]

            # 该页已 success，批量补跑应跳过它
            batch = client.post("/api/v1/wiki/digest/rerun-missing")
            assert batch.status_code == 200
            assert batch.json()["processed"] == 0
    finally:
        del app.state.digest_service_factory


def test_digest_rerun_missing_covers_skipped_pages(isolated_app):
    from app.digest.models import DigestProviderResult
    from app.digest.service import DigestService

    class SkippedProvider:
        name = "null"
        model = "null"

        def configured(self):
            return False

        async def digest(self, digest_input):
            return DigestProviderResult(status="skipped", output=None, model=self.model, warnings=["no key"])

    root = isolated_app["knowledge_base"]
    _write_source_page(root, "never-digested", "从未 digest")  # digest_status: skipped

    app.state.digest_service_factory = lambda: DigestService(provider=SkippedProvider())
    try:
        with TestClient(app) as client:
            batch = client.post("/api/v1/wiki/digest/rerun-missing")
            data = batch.json()
            assert data["processed"] == 1
            assert data["results"][0]["source_slug"] == "never-digested"
            assert data["results"][0]["status"] == "skipped"
    finally:
        del app.state.digest_service_factory


def test_ui_served_at_root(isolated_app):
    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        assert "LLM Wiki 控制台" in resp.text
