import json

import httpx
import pytest

from app.digest.linker import (
    LinkAlignment,
    LinkMention,
    LinkResult,
    NamespacePage,
    SemanticLinker,
    apply_alignments,
    cross_domain_hits,
    link_meta_frontmatter,
    load_namespace,
    shortlist,
)
from app.core.config import settings
from app.digest.models import StructuredDigestCandidate
from app.wiki.domains import INBOX_DOMAIN


@pytest.fixture(autouse=True)
def _pinned_domain_vocabulary(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "finance:金融投资,relationship:婚恋,tech:技术")


# ---------------------------------------------------------------- fakes


class _FakeResponse:
    def __init__(self, content: str) -> None:
        self._content = content

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return {"choices": [{"message": {"content": self._content}}]}


class FakeClientFactory:
    """Yields one scripted outcome (message content str or Exception) per
    model call, mimicking httpx.AsyncClient's context-manager surface."""

    def __init__(self, outcomes: list) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0

    def __call__(self, **kwargs):
        factory = self

        class _Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            async def post(self, url, headers=None, json=None):
                factory.calls += 1
                outcome = factory.outcomes.pop(0)
                if isinstance(outcome, Exception):
                    raise outcome
                return _FakeResponse(outcome)

        return _Client()


def _linker(outcomes: list, attempts: int = 1) -> tuple[SemanticLinker, FakeClientFactory]:
    factory = FakeClientFactory(outcomes)
    linker = SemanticLinker(
        api_key="test-key",
        base_url="https://model.invalid",
        model="test-model",
        attempts=attempts,
        client_factory=factory,
    )
    return linker, factory


def _page(slug: str, title: str, *, kind: str = "concept", domain: str | None = None, aliases: list[str] | None = None) -> NamespacePage:
    return NamespacePage(slug=slug, title=title, aliases=aliases or [], kind=kind, domain=domain)


NAMESPACE = [
    _page("chu-xu", "储蓄"),
    _page("austrian-economics", "Austrian economics", aliases=["奥地利经济学派"]),
]


def _mentions(*names: str) -> list[LinkMention]:
    return [LinkMention(name=name, kind="concept") for name in names]


def _content(alignments: list[dict], source_domain: dict | None = None) -> str:
    payload: dict = {"alignments": alignments}
    if source_domain is not None:
        payload["source_domain"] = source_domain
    return json.dumps(payload, ensure_ascii=False)


# ---------------------------------------------------------------- shortlist


def test_shortlist_returns_everything_under_cap():
    assert shortlist(["储蓄"], NAMESPACE, cap=10) == NAMESPACE


def test_shortlist_over_cap_keeps_overlap_and_exact_hits():
    pages = [
        _page("chu-xu", "储蓄"),
        _page("unrelated-alpha", "Alpha topic"),
        _page("unrelated-beta", "Beta topic"),
        _page("chu-xu-yu-tou-zi", "储蓄与投资"),
    ]
    kept = shortlist(["储蓄"], pages, cap=2)
    slugs = {page.slug for page in kept}
    assert "chu-xu" in slugs  # exact hit survives any cap
    assert "chu-xu-yu-tou-zi" in slugs  # token overlap outranks unrelated pages
    assert "unrelated-beta" not in slugs


def test_cross_domain_hits_require_exact_match():
    others = [
        _page("chen-mo-cheng-ben", "沉没成本", domain="finance"),
        _page("fu-li", "复利", domain="finance"),
    ]
    hits = cross_domain_hits(["沉没成本", "别的"], others)
    assert [page.slug for page in hits] == ["chen-mo-cheng-ben"]


# ---------------------------------------------------------------- link call


@pytest.mark.asyncio
async def test_link_parses_and_keeps_valid_decisions():
    content = _content(
        [
            {"mention": "储蓄", "decision": "existing", "slug": "chu-xu", "reason": "same"},
            {"mention": "比特币", "decision": "new", "reason": "absent"},
            {"mention": "美元霸权终将崩溃", "decision": "discard", "reason": "claim"},
        ]
    )
    linker, factory = _linker([content])
    result = await linker.link(_mentions("储蓄", "比特币", "美元霸权终将崩溃"), NAMESPACE)
    assert factory.calls == 1
    assert result.alignments["储蓄"].decision == "existing"
    assert result.alignments["储蓄"].slug == "chu-xu"
    assert result.alignments["比特币"].decision == "new"
    assert result.alignments["美元霸权终将崩溃"].decision == "discard"
    assert result.warnings == []


@pytest.mark.asyncio
async def test_link_downgrades_out_of_namespace_slug_to_new():
    content = _content([{"mention": "储蓄", "decision": "existing", "slug": "invented-slug", "reason": "?"}])
    linker, _ = _linker([content])
    result = await linker.link(_mentions("储蓄"), NAMESPACE)
    assert result.alignments["储蓄"].decision == "new"
    assert result.alignments["储蓄"].slug is None
    assert any("downgraded to new" in warning for warning in result.warnings)


@pytest.mark.asyncio
async def test_link_existing_slug_from_cross_domain_list_becomes_cross_domain():
    cross = [_page("chen-mo-cheng-ben", "沉没成本", domain="finance")]
    content = _content([{"mention": "沉没成本", "decision": "existing", "slug": "chen-mo-cheng-ben", "reason": "?"}])
    linker, _ = _linker([content])
    result = await linker.link(_mentions("沉没成本"), NAMESPACE, cross_domain=cross)
    assert result.alignments["沉没成本"].decision == "cross_domain"
    assert result.alignments["沉没成本"].slug == "chen-mo-cheng-ben"


@pytest.mark.asyncio
async def test_link_cross_domain_outside_list_downgrades_to_new():
    content = _content([{"mention": "储蓄", "decision": "cross_domain", "slug": "nope", "reason": "?"}])
    linker, _ = _linker([content])
    result = await linker.link(_mentions("储蓄"), NAMESPACE)
    assert result.alignments["储蓄"].decision == "new"


@pytest.mark.asyncio
async def test_link_missing_mentions_warned_for_deterministic_fallback():
    content = _content([{"mention": "储蓄", "decision": "existing", "slug": "chu-xu", "reason": "?"}])
    linker, _ = _linker([content])
    result = await linker.link(_mentions("储蓄", "比特币"), NAMESPACE)
    assert "比特币" not in result.alignments
    assert any("deterministic fallback" in warning for warning in result.warnings)


@pytest.mark.asyncio
async def test_link_retries_broken_json_then_succeeds(monkeypatch):
    import app.digest.linker as linker_module

    async def _no_sleep(_seconds):
        return None

    monkeypatch.setattr(linker_module.asyncio, "sleep", _no_sleep)
    good = _content([{"mention": "储蓄", "decision": "existing", "slug": "chu-xu", "reason": "?"}])
    linker, factory = _linker(["{broken", good], attempts=3)
    result = await linker.link(_mentions("储蓄"), NAMESPACE)
    assert factory.calls == 2
    assert result is not None


@pytest.mark.asyncio
async def test_link_returns_none_after_retry_exhaustion(monkeypatch):
    import app.digest.linker as linker_module

    async def _no_sleep(_seconds):
        return None

    monkeypatch.setattr(linker_module.asyncio, "sleep", _no_sleep)
    linker, factory = _linker(["", httpx.ConnectError("boom"), "{broken"], attempts=3)
    result = await linker.link(_mentions("储蓄"), NAMESPACE)
    assert result is None
    assert factory.calls == 3


@pytest.mark.asyncio
async def test_link_recovers_mention_echoed_with_hint_suffix():
    """Live finding (2026-07-14 relink): the model may echo the whole prompt
    line "name — hint" as the mention; the judgment must be recovered, not
    dropped."""
    content = _content(
        [{"mention": "储蓄 — 储蓄的说明。", "decision": "existing", "slug": "chu-xu", "reason": "?"}]
    )
    linker, _ = _linker([content])
    result = await linker.link(
        [LinkMention(name="储蓄", kind="concept", description="储蓄的说明。")], NAMESPACE
    )
    assert result.alignments["储蓄"].decision == "existing"
    assert result.warnings == []


@pytest.mark.asyncio
async def test_link_batches_mentions_and_merges_results(monkeypatch):
    """Live finding (2026-07-14 relink): a book's ~100 candidates in one call
    overflow max_tokens and truncate the JSON — mentions go out in
    probe-validated batches and results merge."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "digest_link_batch_size", 2)
    batch1 = _content(
        [
            {"mention": "储蓄", "decision": "existing", "slug": "chu-xu", "reason": "?"},
            {"mention": "比特币", "decision": "new", "reason": "?"},
        ],
        source_domain={"domain": "finance", "confidence": "high"},
    )
    batch2 = _content([{"mention": "庞氏骗局", "decision": "new", "reason": "?"}])
    linker, factory = _linker([batch1, batch2])
    result = await linker.link(
        _mentions("储蓄", "比特币", "庞氏骗局"), NAMESPACE, classify_domain=True
    )
    assert factory.calls == 2
    assert set(result.alignments) == {"储蓄", "比特币", "庞氏骗局"}
    assert result.source_domain == "finance"  # classified once, on batch 1


@pytest.mark.asyncio
async def test_link_partial_batch_failure_keeps_other_batches(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "digest_link_batch_size", 1)
    good = _content([{"mention": "储蓄", "decision": "existing", "slug": "chu-xu", "reason": "?"}])
    linker, factory = _linker(["{broken", good], attempts=1)
    result = await linker.link(_mentions("比特币", "储蓄"), NAMESPACE)
    assert factory.calls == 2
    assert set(result.alignments) == {"储蓄"}
    assert any("deterministic fallback for: 比特币" in warning for warning in result.warnings)


@pytest.mark.asyncio
async def test_link_all_batches_failed_returns_none(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "digest_link_batch_size", 20)
    linker, _ = _linker(["{broken"], attempts=1)
    assert await linker.link(_mentions("储蓄"), NAMESPACE) is None


@pytest.mark.asyncio
async def test_link_without_mentions_or_key_is_a_noop():
    linker, factory = _linker([])
    assert await linker.link([], NAMESPACE) is None
    unconfigured = SemanticLinker(api_key=None, base_url="https://model.invalid", model="m")
    assert not unconfigured.configured()
    assert await unconfigured.link(_mentions("储蓄"), NAMESPACE) is None
    assert factory.calls == 0


# ------------------------------------------------------- domain classification


@pytest.mark.asyncio
async def test_source_domain_high_confidence_is_kept():
    content = _content(
        [{"mention": "储蓄", "decision": "existing", "slug": "chu-xu", "reason": "?"}],
        source_domain={"domain": "finance", "confidence": "high"},
    )
    linker, _ = _linker([content])
    result = await linker.link(_mentions("储蓄"), NAMESPACE, classify_domain=True)
    assert result.source_domain == "finance"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "source_domain",
    [
        {"domain": "finance", "confidence": "low"},
        {"domain": "not-a-domain", "confidence": "high"},
    ],
)
async def test_source_domain_low_or_invalid_routes_to_inbox(source_domain):
    content = _content(
        [{"mention": "储蓄", "decision": "existing", "slug": "chu-xu", "reason": "?"}],
        source_domain=source_domain,
    )
    linker, _ = _linker([content])
    result = await linker.link(_mentions("储蓄"), NAMESPACE, classify_domain=True)
    assert result.source_domain == INBOX_DOMAIN


@pytest.mark.asyncio
async def test_classify_domains_maps_invalid_names_to_inbox():
    content = json.dumps(
        {
            "items": [
                {"id": "source-a", "domain": "finance", "confidence": "high"},
                {"id": "source-b", "domain": "made-up", "confidence": "high"},
            ]
        }
    )
    linker, _ = _linker([content])
    results = await linker.classify_domains(
        [{"id": "source-a", "title": "A"}, {"id": "source-b", "title": "B"}]
    )
    assert results["source-a"] == ("finance", "high")
    assert results["source-b"] == (INBOX_DOMAIN, "low")


# ---------------------------------------------------------------- application


def _candidate(candidate_id: str, name: str, *, kind: str = "concept", action: str = "create_concept") -> StructuredDigestCandidate:
    return StructuredDigestCandidate(
        id=candidate_id,
        kind=kind,
        name=name,
        evidence=["E1"],
        proposed_action=action,
        content_sha256="sha",
    )


def test_apply_alignments_maps_every_decision():
    candidates = [
        _candidate("s:C1", "奥地利经济学派"),
        _candidate("s:C2", "比特币"),
        _candidate("s:C3", "美元霸权终将崩溃"),
        _candidate("s:C4", "沉没成本"),
        _candidate("s:C5", "未对齐的候选"),
    ]
    result = LinkResult(
        alignments={
            "奥地利经济学派": LinkAlignment(mention="奥地利经济学派", decision="existing", slug="austrian-economics"),
            "比特币": LinkAlignment(mention="比特币", decision="new"),
            "美元霸权终将崩溃": LinkAlignment(mention="美元霸权终将崩溃", decision="discard"),
            "沉没成本": LinkAlignment(mention="沉没成本", decision="cross_domain", slug="chen-mo-cheng-ben"),
        }
    )
    refined, meta = apply_alignments(candidates, result)
    by_id = {candidate.id: candidate for candidate in refined}
    assert by_id["s:C1"].proposed_action == "update_concept"
    assert by_id["s:C1"].matched_slug == "austrian-economics"
    assert by_id["s:C2"].proposed_action == "create_concept"
    assert by_id["s:C2"].matched_slug is None
    assert by_id["s:C3"].proposed_action == "skip"
    assert by_id["s:C4"].proposed_action == "needs_user_merge"
    assert by_id["s:C4"].matched_slug == "chen-mo-cheng-ben"
    assert by_id["s:C5"].proposed_action == "create_concept"  # untouched
    assert meta == {
        "s:C1": {"decision": "existing", "slug": "austrian-economics"},
        "s:C2": {"decision": "new", "slug": None},
        "s:C3": {"decision": "discard", "slug": None},
        "s:C4": {"decision": "cross_domain", "slug": "chen-mo-cheng-ben"},
    }
    # reason is intentionally dropped from persisted metadata
    assert all("reason" not in entry for entry in meta.values())


def test_apply_alignments_never_unskips_personal_writing_candidates():
    candidate = _candidate("s:C1", "储蓄", action="skip")
    result = LinkResult(
        alignments={"储蓄": LinkAlignment(mention="储蓄", decision="existing", slug="chu-xu")}
    )
    refined, meta = apply_alignments([candidate], result)
    assert refined[0].proposed_action == "skip"
    assert meta == {}


def test_link_meta_frontmatter_shape():
    meta = link_meta_frontmatter("test-model", {"s:C1": {"decision": "existing", "slug": "chu-xu"}})
    assert meta["model"] == "test-model"
    assert meta["status"] == "success"
    assert meta["alignments"]["s:C1"]["slug"] == "chu-xu"
    assert meta["at"]


# ---------------------------------------------------------------- namespace


def test_load_namespace_reads_flat_and_domain_nested_pages(tmp_path):
    wiki = tmp_path / "wiki"
    (wiki / "concepts" / "finance").mkdir(parents=True)
    (wiki / "entities").mkdir(parents=True)
    (wiki / "concepts" / "chu-xu.md").write_text(
        "---\ntype: concept\ntitle: 储蓄\nslug: chu-xu\naliases: [saving]\n---\n"
        "# 储蓄\n\n## Definition\n\n储蓄是延迟消费。第二句不该出现。\n",
        encoding="utf-8",
    )
    (wiki / "concepts" / "finance" / "fu-li.md").write_text(
        "---\ntype: concept\ntitle: 复利\nslug: fu-li\ndomain: finance\n---\n# 复利\n",
        encoding="utf-8",
    )
    (wiki / "entities" / "deepseek.md").write_text(
        "---\ntype: entity\ntitle: DeepSeek\nslug: deepseek\n---\n# DeepSeek\n",
        encoding="utf-8",
    )
    pages = {page.slug: page for page in load_namespace(wiki)}
    assert pages["chu-xu"].domain is None
    assert pages["chu-xu"].aliases == ["saving"]
    assert pages["chu-xu"].definition == "储蓄是延迟消费。"
    assert pages["fu-li"].domain == "finance"
    assert pages["deepseek"].kind == "entity"
