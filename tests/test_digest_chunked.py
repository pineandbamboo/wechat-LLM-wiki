"""Deep digest for long documents: chunking, merging, outline, co-occurrence."""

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
from app.wiki.candidates import ConceptEntityPlanner


def test_split_content_respects_headings_and_limits():
    content = "\n\n".join(f"# 第{i}章\n\n" + ("正文段落。" * 200) for i in range(1, 7))
    chunks = split_content(content, target_chars=1500, max_chunks=10)
    assert 1 < len(chunks) <= 10
    assert chunks[0].heading.startswith("第1章")
    assert all(chunk.text for chunk in chunks)
    # max_chunks 上限强制合并
    few = split_content(content, target_chars=500, max_chunks=3)
    assert len(few) <= 3


def test_split_content_without_headings_falls_back_to_paragraphs():
    content = "\n\n".join("没有标题的段落，" * 60 for _ in range(12))
    chunks = split_content(content, target_chars=2000, max_chunks=8)
    assert len(chunks) >= 2


class ChunkAwareProvider:
    """Returns per-chunk candidates; a synthesis outline on the final call."""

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
                    tags=["economics"],
                    related_questions=["与其他学派差异？"],
                    limitations=[],
                    confidence_notes=["低置信"],
                    outline=[
                        OutlineChapter(title="第一章 渔业起源", concepts=["资本积累", "共同概念"]),
                        OutlineChapter(title="第二章 借贷", concepts=["信贷扩张", "幻觉概念"]),
                    ],
                ),
            )
        # 章节调用：从标题里取章节号，产出差异化候选 + 一个共同候选
        marker = "1" if "第一章" in digest_input.title else "2"
        anchor = digest_input.evidence_anchors[0].id
        unique = DigestCandidate(name="资本积累" if marker == "1" else "信贷扩张", evidence=[anchor])
        shared = DigestCandidate(name="共同概念", description="两章都提到", evidence=[anchor])
        return DigestProviderResult(
            status="success",
            model=self.model,
            output=DigestOutput(
                summary=f"第{marker}章摘要。",
                key_points=[DigestEvidencePoint(text=f"第{marker}章要点", evidence=[anchor])],
                tags=[f"ch{marker}"],
                concept_candidates=[unique, shared],
                entity_candidates=[DigestCandidate(name=f"人物{marker}", evidence=[anchor])],
            ),
        )


def _long_source(tmp_path: Path) -> Path:
    wiki = tmp_path / "wiki"
    (wiki / "sources").mkdir(parents=True)
    (wiki / "concepts").mkdir(parents=True)
    raw_dir = tmp_path / "raw" / "documents" / "book-pkg"
    raw_dir.mkdir(parents=True)
    chapter1 = "# 第一章 渔业起源\n\n" + ("鱼是最初的资本。" * 400)
    chapter2 = "# 第二章 借贷\n\n" + ("储蓄让借贷成为可能。" * 400)
    raw_dir.joinpath("content.md").write_text(chapter1 + "\n\n" + chapter2, encoding="utf-8")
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


@pytest.mark.asyncio
async def test_chunked_digest_builds_skeleton(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "digest_chunk_threshold_chars", 2000)
    monkeypatch.setattr(settings, "digest_chunk_chars", 4000)
    source = _long_source(tmp_path)
    provider = ChunkAwareProvider()

    result = await DigestService(provider=provider).digest_source_page(source)

    assert result.status == "success"
    # 2 章节调用 + 1 综合调用
    assert len(provider.calls) == 3
    text = source.read_text(encoding="utf-8")
    _, fm_text, body = text.split("---", 2)
    fm = yaml.safe_load(fm_text)
    assert fm["digest_mode"] == "chunked"
    assert fm["digest_chunks"] == 2
    # 候选跨章节去重：共同概念只出现一次，group 记录首次出现章节
    names = [c["name"] for c in fm["digest_candidates"]]
    assert names.count("共同概念") == 1
    shared = next(c for c in fm["digest_candidates"] if c["name"] == "共同概念")
    assert shared["group"] == 1
    assert {"资本积累", "信贷扩张"} <= set(names)
    # 大纲落地 + wikilink + 未证实概念被剔除
    assert "## Structure Outline" in body
    assert "[[zi-ben-ji-lei|资本积累]]" in body
    assert "幻觉概念" not in body
    # 综合摘要 + 全书 Evidence 锚点带章节命名空间
    assert "全书讲经济学原理" in body
    assert "- E1-1 [" in body and "- E2-1 [" in body
    # Structure Outline 紧跟 Key Points 之后
    assert body.find("## Key Points") < body.find("## Structure Outline") < body.find("## Concepts Extracted")


@pytest.mark.asyncio
async def test_chunked_digest_unchanged_skip_uses_full_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "digest_chunk_threshold_chars", 2000)
    source = _long_source(tmp_path)
    provider = ChunkAwareProvider()
    service = DigestService(provider=provider)

    first = await service.digest_source_page(source)
    calls_after_first = len(provider.calls)
    second = await service.digest_source_page(source)

    assert first.status == "success"
    assert second.status == "unchanged"
    assert len(provider.calls) == calls_after_first  # 未再调用模型


@pytest.mark.asyncio
async def test_safe_create_writes_co_extracted_related_links(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "digest_chunk_threshold_chars", 2000)
    source = _long_source(tmp_path)
    await DigestService(provider=ChunkAwareProvider()).digest_source_page(source)

    planner = ConceptEntityPlanner(root=tmp_path)
    plan = planner.plan_source(source)
    created = planner.apply_safe_creates(plan)

    assert created.created_paths
    capital = tmp_path / "wiki" / "concepts" / "zi-ben-ji-lei.md"
    assert capital.exists()
    page = capital.read_text(encoding="utf-8")
    # 同章节共现：资本积累(第1章) 与 共同概念(第1章)、人物1(第1章) 互链
    assert "## Related Concepts" in page
    assert "[[gong-tong-gai-nian|共同概念]]" in page
    # 不与第2章的概念互链
    assert "信贷扩张" not in page
