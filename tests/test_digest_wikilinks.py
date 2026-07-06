"""P-Graph.1: digest candidate sections render Obsidian-compatible wikilinks."""

from pathlib import Path

import pytest
import yaml

from app.digest.models import DigestCandidate, DigestEvidencePoint, DigestOutput, DigestProviderResult
from app.digest.service import DigestService
from scripts.wiki_relink import relink_source


class FakeProvider:
    name = "fake"
    model = "fake-model"

    def __init__(self, output: DigestOutput) -> None:
        self.output = output

    def configured(self) -> bool:
        return True

    async def digest(self, digest_input) -> DigestProviderResult:
        return DigestProviderResult(status="success", output=self.output, model=self.model)


def _output(concept_name: str = "知识图谱") -> DigestOutput:
    return DigestOutput(
        summary="Summary.",
        key_points=[DigestEvidencePoint(text="Point.", evidence=["E1"])],
        tags=["graph"],
        concept_candidates=[DigestCandidate(name=concept_name, description="desc", evidence=["E1"])],
        entity_candidates=[],
        related_questions=[],
        limitations=[],
        confidence_notes=[],
    )


def _write_source(tmp_path: Path, *, personal: bool = False) -> Path:
    wiki = tmp_path / "wiki"
    (wiki / "sources").mkdir(parents=True)
    (wiki / "concepts").mkdir(parents=True)
    source_type = "source_type: personal-writing\n" if personal else ""
    source = wiki / "sources" / "graph-target.md"
    source.write_text(
        f"""---
type: source
title: Graph Target
slug: graph-target
platform: web
{source_type}content_sha256: hash-1
---
# Graph Target

## Extracted Content

Evidence paragraph.

## Concepts Extracted

- 待 LLM 提取。

## Entities Extracted

- 待 LLM 提取。
""",
        encoding="utf-8",
    )
    return source


@pytest.mark.asyncio
async def test_unmatched_candidate_links_to_expected_slug(tmp_path):
    source = _write_source(tmp_path)
    await DigestService(provider=FakeProvider(_output())).digest_source_page(source)
    body = source.read_text(encoding="utf-8")
    # 未匹配候选 → 链接到 safe-create 将使用的 slug（Obsidian ghost 节点）
    assert "[[zhi-shi-tu-pu|知识图谱]]" in body


@pytest.mark.asyncio
async def test_matched_candidate_links_to_existing_page(tmp_path):
    source = _write_source(tmp_path)
    concept = tmp_path / "wiki" / "concepts" / "zhi-shi-tu-pu.md"
    concept.write_text(
        "---\ntype: concept\ntitle: 知识图谱\nslug: zhi-shi-tu-pu\n---\n# 知识图谱\n",
        encoding="utf-8",
    )
    await DigestService(provider=FakeProvider(_output())).digest_source_page(source)
    text = source.read_text(encoding="utf-8")
    assert "[[zhi-shi-tu-pu|知识图谱]]" in text
    _, fm_text, _ = text.split("---", 2)
    fm = yaml.safe_load(fm_text)
    assert fm["digest_candidates"][0]["matched_slug"] == "zhi-shi-tu-pu"


@pytest.mark.asyncio
async def test_personal_writing_keeps_plain_text(tmp_path):
    source = _write_source(tmp_path, personal=True)
    await DigestService(provider=FakeProvider(_output())).digest_source_page(source)
    body = source.read_text(encoding="utf-8")
    assert "知识图谱" in body
    assert "[[zhi-shi-tu-pu" not in body


@pytest.mark.asyncio
async def test_relink_script_upgrades_legacy_page(tmp_path):
    source = _write_source(tmp_path)
    await DigestService(provider=FakeProvider(_output())).digest_source_page(source)
    # 模拟 P-Graph.1 之前的旧页面：把 wikilink 打回纯文本
    legacy = source.read_text(encoding="utf-8").replace("[[zhi-shi-tu-pu|知识图谱]]", "知识图谱")
    source.write_text(legacy, encoding="utf-8")
    assert "[[zhi-shi-tu-pu" not in source.read_text(encoding="utf-8")

    changed = relink_source(source)

    assert changed is True
    assert "[[zhi-shi-tu-pu|知识图谱]]" in source.read_text(encoding="utf-8")
    # 幂等：再跑一次不再变化
    assert relink_source(source) is False
