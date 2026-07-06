"""Deep digest v2: chunking, hierarchy outline, noise filtering, reliability."""

from pathlib import Path

import pytest
import yaml

from app.core.config import settings
from app.digest.chunking import split_content
from app.digest.models import (
    DigestCandidate,
    DigestEvidencePoint,
    DigestOutput,
    DigestProviderResult,
    OutlineChapter,
)
from app.digest.service import DigestService
from app.digest.validator import DigestValidator
from app.wiki.candidates import ConceptEntityPlanner


def test_split_content_respects_headings_and_limits():
    content = "\n\n".join(f"# 第{i}章\n\n" + ("正文段落。" * 200) for i in range(1, 7))
    chunks = split_content(content, target_chars=1500, max_chunks=10)
    assert 1 < len(chunks) <= 10
    assert chunks[0].heading.startswith("第1章")
    assert all(chunk.text for chunk in chunks)
    few = split_content(content, target_chars=500, max_chunks=3)
    assert len(few) <= 3


def test_split_content_without_headings_falls_back_to_paragraphs():
    content = "\n\n".join("没有标题的段落，" * 60 for _ in range(12))
    chunks = split_content(content, target_chars=2000, max_chunks=8)
    assert len(chunks) >= 2


CHAPTER_MARKS = {"第一章": 1, "第二章": 2, "第三章": 3}


class ChunkAwareProvider:
    """Per-chapter candidates; a synthesis outline on the final call.

    Every chapter yields its own concept plus a shared concept; entities:
    one recurring entity every chapter, one incidental per chapter."""

    name = "fake"
    model = "fake-model"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def configured(self) -> bool:
        return True

    async def digest(self, digest_input) -> DigestProviderResult:
        self.calls.append(digest_input.title)
        if "document synthesis" in digest_input.title:
            return DigestProviderResult(
                status="success",
                model=self.model,
                output=DigestOutput(
                    summary="全书讲经济学原理。",
                    key_points=[DigestEvidencePoint(text="总论点", evidence=["S1"])],
                    tags=["economics", "经济学"],
                    confidence_notes=["低置信"],
                    outline=[
                        OutlineChapter(title="起源篇", concepts=["概念1", "共同概念"]),
                        OutlineChapter(title="信贷篇", concepts=["概念2", "幻觉概念"]),
                        OutlineChapter(title="危机篇", concepts=["概念3"]),
                    ],
                ),
            )
        marker = next((n for mark, n in CHAPTER_MARKS.items() if mark in digest_input.title), 1)
        anchor = digest_input.evidence_anchors[0].id
        return DigestProviderResult(
            status="success",
            model=self.model,
            output=DigestOutput(
                summary=f"第{marker}章摘要。",
                key_points=[DigestEvidencePoint(text=f"第{marker}章要点", evidence=[anchor])],
                tags=[f"ch{marker}"],
                concept_candidates=[
                    DigestCandidate(name=f"概念{marker}", evidence=[anchor]),
                    DigestCandidate(name="共同概念", description="每章都提到", evidence=[anchor]),
                ],
                entity_candidates=[
                    DigestCandidate(name="常驻人物", description="贯穿全书", evidence=[anchor]),
                    DigestCandidate(name=f"路人{marker}", description="只出现一次", evidence=[anchor]),
                ],
            ),
        )


def _long_source(tmp_path: Path) -> Path:
    wiki = tmp_path / "wiki"
    (wiki / "sources").mkdir(parents=True)
    (wiki / "concepts").mkdir(parents=True)
    raw_dir = tmp_path / "raw" / "documents" / "book-pkg"
    raw_dir.mkdir(parents=True)
    chapters = [
        "# 第一章 渔业起源\n\n" + ("鱼是最初的资本。" * 300),
        "# 第二章 借贷\n\n" + ("储蓄让借贷成为可能。" * 300),
        "# 第三章 危机\n\n" + ("挤兑让银行崩溃。" * 300),
    ]
    raw_dir.joinpath("content.md").write_text("\n\n".join(chapters), encoding="utf-8")
    source = wiki / "sources" / "deep-book.md"
    source.write_text(
        f"""---
type: source
title: 深挖测试书
slug: deep-book
platform: document
raw_path: {raw_dir.as_posix()}
content_sha256: page-hash
---
# 深挖测试书

## Key Points

- 待 LLM 提取。

## Extracted Content

（页面内截断的内容）

## Concepts Extracted

- 待 LLM 提取。

## Entities Extracted

- 待 LLM 提取。
""",
        encoding="utf-8",
    )
    return source


@pytest.fixture
def chunk_env(monkeypatch):
    monkeypatch.setattr(settings, "digest_chunk_threshold_chars", 2000)
    monkeypatch.setattr(settings, "digest_chunk_chars", 4000)
    monkeypatch.setattr(settings, "digest_concurrency", 2)


@pytest.mark.asyncio
async def test_chunked_digest_builds_hierarchy(tmp_path, chunk_env):
    source = _long_source(tmp_path)
    provider = ChunkAwareProvider()

    result = await DigestService(provider=provider).digest_source_page(source)

    assert result.status == "success"
    assert len(provider.calls) == 4  # 3 章节 + 1 综合
    text = source.read_text(encoding="utf-8")
    _, fm_text, body = text.split("---", 2)
    fm = yaml.safe_load(fm_text)
    assert fm["digest_mode"] == "chunked"
    assert fm["digest_chunks"] == 3

    names = [c["name"] for c in fm["digest_candidates"]]
    # 概念跨章去重；章节局部概念保留
    assert names.count("共同概念") == 1
    assert {"概念1", "概念2", "概念3"} <= set(names)
    # 实体降噪：单章路人被剔除，贯穿实体保留
    assert "常驻人物" in names
    assert not any(n.startswith("路人") for n in names)

    # 综合轮 outline 穿过 validator 存活（标题是综合轮独有的"起源篇"而非章节标题）
    assert "## Structure Outline" in body
    assert "起源篇" in body
    assert "[[gai-nian-1|概念1]]" in body
    assert "幻觉概念" not in body  # 未证实概念被剔除

    # 层级结构进入 frontmatter，供图谱 API 使用
    outline = fm["digest_outline"]
    assert [ch["title"] for ch in outline] == ["起源篇", "信贷篇", "危机篇"]
    assert outline[0]["concepts"][0]["slug"] == "gai-nian-1"

    # 中文 tag 不再被拒
    assert "经济学" in fm["tags"]


@pytest.mark.asyncio
async def test_chunked_digest_unchanged_skip_uses_full_hash(tmp_path, chunk_env):
    source = _long_source(tmp_path)
    provider = ChunkAwareProvider()
    service = DigestService(provider=provider)

    first = await service.digest_source_page(source)
    calls_after_first = len(provider.calls)
    second = await service.digest_source_page(source)

    assert first.status == "success"
    assert second.status == "unchanged"
    assert len(provider.calls) == calls_after_first


@pytest.mark.asyncio
async def test_safe_create_pages_stay_simple(tmp_path, chunk_env):
    source = _long_source(tmp_path)
    await DigestService(provider=ChunkAwareProvider()).digest_source_page(source)

    planner = ConceptEntityPlanner(root=tmp_path)
    plan = planner.plan_source(source)
    created = planner.apply_safe_creates(plan)

    assert created.created_paths
    concept = tmp_path / "wiki" / "concepts" / "gai-nian-1.md"
    assert concept.exists()
    page = concept.read_text(encoding="utf-8")
    # 共现网状已按需求移除：概念页只回链来源，不互链其它概念
    assert "Related Concepts" not in page
    assert "[[deep-book|深挖测试书]]" in page


def test_validator_accepts_cjk_tags_and_keeps_outline():
    validator = DigestValidator()
    output = DigestOutput(
        summary="s",
        tags=["经济学", "economics", "BAD TAG!"],
        outline=[OutlineChapter(title="第一章", concepts=["A", "  "])],
    )
    result = validator.validate(output, valid_anchor_ids=set(), is_personal_writing=False)
    assert result.output is not None
    assert result.output.tags == ["经济学", "economics"]
    assert result.output.outline[0].title == "第一章"
    assert result.output.outline[0].concepts == ["A"]
    assert any("invalid tag" in w for w in result.warnings)
