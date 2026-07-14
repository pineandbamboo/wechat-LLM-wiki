"""P-D3.3: merge-draft generation, the review queue, and the human write
gate (approve -> Definition/Contradictions/QUESTIONS.md; reject -> mark only)."""

import json

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core.config import settings
from app.digest.merger import (
    MergeDraftOutput,
    MergeDrafter,
    append_contradictions,
    append_open_questions,
    collect_new_evidence,
    extract_definition,
    replace_definition,
)
from app.main import app


# ---------------------------------------------------------------- helpers


def _write(path, frontmatter: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body,
        encoding="utf-8",
    )


def _seed(root) -> None:
    _write(
        root / "wiki" / "concepts" / "chu-xu.md",
        {"type": "concept", "title": "储蓄", "slug": "chu-xu", "confidence": "low", "supporting_sources": []},
        "# 储蓄\n\n## Definition\n\n待审阅。\n\n## Source Evidence\n\n",
    )
    _write(
        root / "wiki" / "sources" / "source-b.md",
        {
            "type": "source",
            "title": "Source B",
            "slug": "source-b",
            "platform": "web",
            "content_sha256": "hash-b",
            "digest_candidates": [
                {
                    "id": "source-b:C1",
                    "kind": "concept",
                    "name": "储蓄",
                    "description": "储蓄是资本形成的前提。",
                    "evidence": ["E1", "E2"],
                    "confidence": "low",
                    "matched_slug": "chu-xu",
                    "proposed_action": "update_concept",
                    "review_status": "candidate",
                    "generated_by": "llm",
                    "model": "test",
                    "content_sha256": "hash-b",
                    "external_fact_support": True,
                }
            ],
        },
        "# Source B\n\n## Summary\n\n谈储蓄。\n\n## Evidence\n\n"
        "- E1 [第一章] 储蓄是延迟消费，为投资提供资本。\n"
        "- E2 [第二章] 没有储蓄的经济体无法扩大生产。\n",
    )


class FakeDrafter:
    model = "fake-drafter"

    def __init__(self, output: MergeDraftOutput | None) -> None:
        self.output = output
        self.calls = 0
        self.last_kwargs: dict = {}

    def configured(self) -> bool:
        return True

    async def draft(self, *, title, definition, new_evidence, skill_text=None):
        self.calls += 1
        self.last_kwargs = {
            "title": title,
            "definition": definition,
            "evidence": new_evidence,
            "skill_text": skill_text,
        }
        return self.output


OUTPUT = MergeDraftOutput(
    definition="储蓄是延迟消费以积累资本的行为，是投资与生产扩张的前提。",
    contradictions=["A 来源称储蓄推动增长，B 来源称过度储蓄抑制需求"],
    see_also=["chu-xu-yu-tou-zi"],
)


# ---------------------------------------------------------------- unit


def test_definition_section_roundtrip():
    body = "# T\n\n## Definition\n\n旧定义。\n\n## Source Evidence\n\n- x\n"
    assert extract_definition(body) == "旧定义。"
    replaced = replace_definition(body, "新定义。")
    assert extract_definition(replaced) == "新定义。"
    assert "## Source Evidence" in replaced


def test_append_contradictions_is_idempotent():
    body = "# T\n\n## Definition\n\nd\n"
    once = append_contradictions(body, ["A 与 B 冲突"])
    twice = append_contradictions(once, ["A 与 B 冲突"])
    assert once.count("A 与 B 冲突") == 1
    assert once == twice
    assert "## Contradictions" in once


def test_append_open_questions_creates_and_dedupes(tmp_path):
    wiki = tmp_path / "wiki"
    assert append_open_questions(wiki, ["问题一？"]) == 1
    assert append_open_questions(wiki, ["问题一？", "问题二？"]) == 1
    text = (wiki / "QUESTIONS.md").read_text(encoding="utf-8")
    open_section = text.split("## Resolved Questions")[0]
    assert "- 问题一？" in open_section and "- 问题二？" in open_section


def test_collect_new_evidence_resolves_anchor_texts(tmp_path):
    _seed(tmp_path)
    items = collect_new_evidence(
        tmp_path / "wiki",
        [{"source_slug": "source-b", "evidence": ["E1", "E2", "E9"]}],
        only_source_slug="source-b",
    )
    assert [item["anchor"] for item in items] == ["E1", "E2"]  # E9 unresolvable
    assert items[0]["source_title"] == "Source B"
    assert "延迟消费" in items[0]["text"]
    assert collect_new_evidence(tmp_path / "wiki", [{"source_slug": "missing", "evidence": ["E1"]}]) == []


@pytest.mark.asyncio
async def test_merge_drafter_parses_and_injects_skill():
    captured = {}

    class _Factory:
        def __call__(self, **kwargs):
            class _Client:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *exc):
                    return False

                async def post(self, url, headers=None, json=None):
                    captured["system"] = json["messages"][0]["content"]

                    class _Resp:
                        def raise_for_status(self):
                            pass

                        def json(self):
                            return {
                                "choices": [
                                    {
                                        "message": {
                                            "content": OUTPUT.model_dump_json()
                                        }
                                    }
                                ]
                            }

                    return _Resp()

            return _Client()

    drafter = MergeDrafter(api_key="k", base_url="https://x", model="m", attempts=1, client_factory=_Factory())
    output = await drafter.draft(
        title="储蓄",
        definition="待审阅。",
        new_evidence=[{"source_title": "S", "anchor": "E1", "text": "t"}],
        skill_text="## 矛盾处理\n宁多勿并。",
    )
    assert output.definition.startswith("储蓄是")
    assert "宁多勿并" in captured["system"]


@pytest.mark.asyncio
async def test_merge_drafter_returns_none_after_retry_exhaustion():
    class _Factory:
        def __call__(self, **kwargs):
            class _Client:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *exc):
                    return False

                async def post(self, url, headers=None, json=None):
                    class _Resp:
                        def raise_for_status(self):
                            pass

                        def json(self):
                            return {"choices": [{"message": {"content": "{broken"}}]}

                    return _Resp()

            return _Client()

    drafter = MergeDrafter(api_key="k", base_url="https://x", model="m", attempts=1, client_factory=_Factory())
    assert (
        await drafter.draft(title="t", definition="d", new_evidence=[{"anchor": "E1", "text": "x"}])
    ) is None


# ---------------------------------------------------------------- API flow


def test_generate_review_and_approve_flow(isolated_app):
    root = isolated_app["knowledge_base"]
    _seed(root)
    fake = FakeDrafter(OUTPUT)
    app.state.merge_drafter_factory = lambda: fake
    try:
        with TestClient(app) as client:
            generated = client.post("/api/v1/wiki/merge-drafts/generate", json={"source_slug": "source-b"})
            assert generated.status_code == 200
            drafts = generated.json()["drafts"]
            assert len(drafts) == 1
            assert drafts[0]["id"] == "chu-xu--source-b"
            assert fake.last_kwargs["definition"] == "待审阅。"
            assert len(fake.last_kwargs["evidence"]) == 2

            # queue file persisted, pending re-generation is skipped
            again = client.post("/api/v1/wiki/merge-drafts/generate", json={"source_slug": "source-b"})
            assert again.json()["drafts"] == []
            assert again.json()["skipped"][0]["reason"] == "pending draft exists"

            listing = client.get("/api/v1/wiki/merge-drafts")
            assert [draft["id"] for draft in listing.json()["drafts"]] == ["chu-xu--source-b"]

            resolved = client.post(
                "/api/v1/wiki/merge-drafts/resolve",
                json={"draft_id": "chu-xu--source-b", "approve": True},
            )
            assert resolved.status_code == 200
            assert resolved.json()["status"] == "applied"
            assert resolved.json()["questions_added"] == 1
    finally:
        del app.state.merge_drafter_factory

    page = (root / "wiki" / "concepts" / "chu-xu.md").read_text(encoding="utf-8")
    assert "储蓄是延迟消费以积累资本的行为" in page
    assert "待审阅。" not in page.split("## Definition")[1].split("##")[0]
    assert "## Contradictions" in page
    assert "过度储蓄抑制需求" in page
    questions = (root / "wiki" / "QUESTIONS.md").read_text(encoding="utf-8")
    assert "「储蓄」的证据矛盾" in questions
    # resolving twice is a conflict, not a double-write
    draft_file = root / "outputs" / "merge-drafts" / "chu-xu--source-b.json"
    assert json.loads(draft_file.read_text(encoding="utf-8"))["status"] == "applied"


def test_reject_marks_draft_without_touching_page(isolated_app):
    root = isolated_app["knowledge_base"]
    _seed(root)
    app.state.merge_drafter_factory = lambda: FakeDrafter(OUTPUT)
    try:
        with TestClient(app) as client:
            client.post("/api/v1/wiki/merge-drafts/generate", json={"source_slug": "source-b"})
            before = (root / "wiki" / "concepts" / "chu-xu.md").read_text(encoding="utf-8")
            resolved = client.post(
                "/api/v1/wiki/merge-drafts/resolve",
                json={"draft_id": "chu-xu--source-b", "approve": False},
            )
            assert resolved.json()["status"] == "rejected"
            assert (root / "wiki" / "concepts" / "chu-xu.md").read_text(encoding="utf-8") == before
            second = client.post(
                "/api/v1/wiki/merge-drafts/resolve",
                json={"draft_id": "chu-xu--source-b", "approve": True},
            )
            assert second.status_code == 409
    finally:
        del app.state.merge_drafter_factory


def test_generate_respects_cap_and_missing_provider(isolated_app, monkeypatch):
    root = isolated_app["knowledge_base"]
    _seed(root)
    monkeypatch.setattr(settings, "digest_max_merge_drafts", 0)
    app.state.merge_drafter_factory = lambda: FakeDrafter(OUTPUT)
    try:
        with TestClient(app) as client:
            capped = client.post("/api/v1/wiki/merge-drafts/generate", json={"source_slug": "source-b"})
            assert capped.json()["drafts"] == []
            assert capped.json()["skipped"][0]["reason"] == "cap reached"
    finally:
        del app.state.merge_drafter_factory
    app.state.merge_drafter_factory = lambda: None
    try:
        with TestClient(app) as client:
            missing = client.post("/api/v1/wiki/merge-drafts/generate", json={"source_slug": "source-b"})
            assert missing.status_code == 503
    finally:
        del app.state.merge_drafter_factory
