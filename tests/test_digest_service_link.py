"""P-D3.1 Stage B wiring: DigestService runs one semantic link call after
compile, persists the refined candidates plus the `digest_link` audit map,
and classifies untagged sources into a domain (low confidence -> inbox)."""

from pathlib import Path

import pytest
import yaml

from app.core.config import settings
from app.digest.linker import LinkAlignment, LinkResult
from app.digest.models import DigestCandidate, DigestEvidencePoint, DigestOutput, DigestProviderResult
from app.digest.service import DigestService


@pytest.fixture(autouse=True)
def _pinned_domain_vocabulary(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "finance:金融投资,relationship:婚恋,tech:技术")


class FakeDigestProvider:
    name = "deepseek"
    model = "deepseek-v4-pro"

    def __init__(self, output: DigestOutput | None) -> None:
        self.output = output

    def configured(self) -> bool:
        return True

    async def digest(self, digest_input):
        return DigestProviderResult(status="success", output=self.output, model=self.model, warnings=[])


class FakeLinker:
    model = "fake-linker"
    attempts = 3

    def __init__(self, result: LinkResult | None) -> None:
        self.result = result
        self.calls = 0
        self.last_kwargs: dict = {}

    def configured(self) -> bool:
        return True

    async def link(self, mentions, namespace, *, cross_domain=None, classify_domain=False, skill_text=None):
        self.calls += 1
        self.last_kwargs = {
            "mentions": [mention.name for mention in mentions],
            "namespace": [page.slug for page in namespace],
            "cross_domain": [page.slug for page in cross_domain or []],
            "classify_domain": classify_domain,
            "skill_text": skill_text,
        }
        return self.result


def _output() -> DigestOutput:
    return DigestOutput(
        summary="Digest summary.",
        key_points=[DigestEvidencePoint(text="Point.", evidence=["E1"])],
        tags=["digest"],
        concept_candidates=[
            DigestCandidate(name="奥地利经济学派", description="经济学流派。", evidence=["E1"])
        ],
        entity_candidates=[],
    )


def _wiki_source(tmp_path: Path) -> Path:
    source = tmp_path / "wiki" / "sources" / "digest-target.md"
    source.parent.mkdir(parents=True)
    source.write_text(
        """---
type: source
title: Digest Target
slug: digest-target
platform: web
source_url: https://example.com
collected_at: "2026-07-02T00:00:00+00:00"
raw_path: /tmp/raw
raw_sha256: rawhash
content_sha256: source-hash
---
# Digest Target

## Extracted Content

Digest evidence paragraph.
""",
        encoding="utf-8",
    )
    return source


def _existing_concept(tmp_path: Path) -> None:
    page = tmp_path / "wiki" / "concepts" / "austrian-economics.md"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(
        "---\ntype: concept\ntitle: Austrian economics\nslug: austrian-economics\n---\n"
        "# Austrian economics\n\n## Definition\n\n经济学流派。\n",
        encoding="utf-8",
    )


def _frontmatter(source: Path) -> dict:
    _, fm_text, _ = source.read_text(encoding="utf-8").split("---", 2)
    return yaml.safe_load(fm_text)


@pytest.mark.asyncio
async def test_link_stage_persists_alignments_domain_and_refined_candidates(tmp_path):
    source = _wiki_source(tmp_path)
    _existing_concept(tmp_path)
    linker = FakeLinker(
        LinkResult(
            alignments={
                "奥地利经济学派": LinkAlignment(
                    mention="奥地利经济学派", decision="existing", slug="austrian-economics", reason="translation"
                )
            },
            source_domain="finance",
        )
    )
    service = DigestService(provider=FakeDigestProvider(_output()), linker=linker)

    result = await service.digest_source_page(source)

    assert result.status == "success"
    assert linker.calls == 1
    assert linker.last_kwargs["classify_domain"] is True
    assert linker.last_kwargs["namespace"] == ["austrian-economics"]
    fm = _frontmatter(source)
    candidate = fm["digest_candidates"][0]
    assert candidate["matched_slug"] == "austrian-economics"
    assert candidate["proposed_action"] == "update_concept"
    assert fm["domain"] == "finance"
    assert fm["digest_link"]["model"] == "fake-linker"
    assert fm["digest_link"]["status"] == "success"
    assert fm["digest_link"]["alignments"] == {
        "digest-target:C1": {"decision": "existing", "slug": "austrian-economics"}
    }


@pytest.mark.asyncio
async def test_link_stage_failure_falls_back_to_string_matching(tmp_path):
    source = _wiki_source(tmp_path)
    _existing_concept(tmp_path)
    linker = FakeLinker(None)  # retries exhausted
    service = DigestService(provider=FakeDigestProvider(_output()), linker=linker)

    result = await service.digest_source_page(source)

    assert result.status == "success"
    fm = _frontmatter(source)
    assert fm["digest_link"]["status"] == "fallback"
    assert fm["digest_link"]["alignments"] == {}
    # string matcher cannot bridge the cross-language name -> create stays
    assert fm["digest_candidates"][0]["proposed_action"] == "create_concept"
    assert "domain" not in fm
    assert any("kept deterministic string matching" in warning for warning in fm["digest_warnings"])


@pytest.mark.asyncio
async def test_source_domain_tag_scopes_namespace_and_skips_classification(tmp_path):
    source = _wiki_source(tmp_path)
    text = source.read_text(encoding="utf-8").replace("slug: digest-target", "slug: digest-target\ndomain: finance")
    source.write_text(text, encoding="utf-8")
    _existing_concept(tmp_path)  # undomained page stays visible to any domain
    other = tmp_path / "wiki" / "concepts" / "relationship"
    other.mkdir(parents=True)
    (other / "yi-lai.md").write_text(
        "---\ntype: concept\ntitle: 依赖\nslug: yi-lai\ndomain: relationship\n---\n# 依赖\n",
        encoding="utf-8",
    )
    linker = FakeLinker(LinkResult(alignments={}))
    service = DigestService(provider=FakeDigestProvider(_output()), linker=linker)

    await service.digest_source_page(source)

    assert linker.last_kwargs["classify_domain"] is False
    assert linker.last_kwargs["namespace"] == ["austrian-economics"]
    assert "yi-lai" not in linker.last_kwargs["namespace"]
    assert _frontmatter(source)["domain"] == "finance"


@pytest.mark.asyncio
async def test_no_linker_means_no_digest_link_frontmatter(tmp_path):
    source = _wiki_source(tmp_path)
    service = DigestService(provider=FakeDigestProvider(_output()))

    await service.digest_source_page(source)

    fm = _frontmatter(source)
    assert "digest_link" not in fm
    assert "domain" not in fm


@pytest.mark.asyncio
async def test_personal_writing_never_reaches_the_linker(tmp_path):
    source = _wiki_source(tmp_path)
    text = source.read_text(encoding="utf-8").replace(
        "platform: web", "platform: personal\nsource_type: personal-writing"
    )
    source.write_text(text, encoding="utf-8")
    linker = FakeLinker(LinkResult(alignments={}))
    service = DigestService(provider=FakeDigestProvider(_output()), linker=linker)

    await service.digest_source_page(source)

    assert linker.calls == 0
