import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from app.credentials import CredentialError
from app.ingest.processor import IngestProcessor
from app.models.item import ItemStatus
from app.models.parsed import ParsedItem
from app.repositories.items import ItemRepository


class FakeAdapter:
    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        (raw_dir / "original.html").write_text("<html><title>Fake</title><body>Body</body></html>", encoding="utf-8")
        return ParsedItem(
            title="Fake Page",
            platform="web",
            source_url=url,
            canonical_source=url,
            collected_at=datetime.now(timezone.utc),
            media_type="article",
            text="Body",
            markdown="# Fake Page\n\n## Content\n\nBody\n",
        )


class FakeHashAdapter:
    def __init__(self, title: str, content_hash: str) -> None:
        self.title = title
        self.content_hash = content_hash

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        (raw_dir / "original.html").write_text("<html><title>Fake</title><body>Body</body></html>", encoding="utf-8")
        return ParsedItem(
            title=self.title,
            platform="wechat_article",
            source_url=url,
            canonical_source=url,
            collected_at=datetime.now(timezone.utc),
            media_type="article",
            text="Body",
            markdown=f"# {self.title}\n\n## Content\n\nBody\n",
            raw_metadata={"content_hash": self.content_hash},
        )


class CredentialFailingAdapter:
    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        raise CredentialError(
            platform="bilibili",
            status="required",
            message="Bilibili reports subtitle tracks require login; set BILIBILI_COOKIE or BILIBILI_COOKIE_FILE and retry.",
        )


@pytest.mark.asyncio
async def test_ingest_happy_path_with_weknora_skipped(isolated_app):
    kb = isolated_app["knowledge_base"]
    repo = ItemRepository()
    item = repo.create("https://example.com/a", text=None, note="note", tags=["test"])
    processor = IngestProcessor(repo)
    processor.adapters.get = lambda platform: FakeAdapter()

    result = await processor.process(item.id)

    assert result.status == ItemStatus.synced.value
    assert result.platform == "web"
    assert result.raw_path
    assert result.raw_sha256
    assert result.source_page_path
    assert result.sync_status == "skipped"
    assert result.sync_detail is not None
    assert result.sync_detail["overall"] == "skipped"
    assert result.weknora_sync_status == "skipped"
    assert result.error_message is None

    raw_path = Path(result.raw_path)
    assert (raw_path / "metadata.json").exists()
    assert (raw_path / "content.md").exists()
    assert (raw_path / "raw_url.txt").read_text(encoding="utf-8").strip() == "https://example.com/a"

    source_path = Path(result.source_page_path)
    text = source_path.read_text(encoding="utf-8")
    _, fm_text, _ = text.split("---", 2)
    fm = yaml.safe_load(fm_text)
    assert fm["type"] == "source"
    assert fm["raw_sha256"] == result.raw_sha256
    assert fm["raw_package_path"] == result.raw_path
    assert fm["sync_status"] == "skipped"
    assert fm["sync_targets"] == []
    assert fm["weknora_sync_status"] == "skipped"
    assert fm["questions_checked_at"]
    assert fm["question_matches"] == []
    assert "weknora_sync_error" not in fm
    sync_state = kb / "wiki" / ".sync" / f"{source_path.stem}.json"
    assert sync_state.exists()
    assert json.loads(sync_state.read_text(encoding="utf-8"))["sinks"] == {}

    log = (kb / "wiki" / "log.md").read_text(encoding="utf-8")
    assert f" | questions | {item.id} | completed | " in log
    assert f" | ingest | {item.id} | synced | " in log


@pytest.mark.asyncio
async def test_ingest_detects_duplicate_by_content_hash(isolated_app):
    kb = isolated_app["knowledge_base"]
    repo = ItemRepository()
    processor = IngestProcessor(repo)

    first = repo.create("https://mp.weixin.qq.com/s/first", text=None, note=None, tags=[])
    processor.adapters.get = lambda platform: FakeHashAdapter("First WeChat", "same-content-hash")
    first_result = await processor.process(first.id)

    second = repo.create("https://mp.weixin.qq.com/s/second", text=None, note=None, tags=[])
    processor.adapters.get = lambda platform: FakeHashAdapter("Second WeChat", "same-content-hash")
    second_result = await processor.process(second.id)

    assert first_result.status == ItemStatus.synced.value
    assert second_result.status == ItemStatus.duplicate.value
    assert second_result.source_page_path == first_result.source_page_path
    assert second_result.sync_status == "skipped"
    assert second_result.weknora_sync_status == "skipped"
    log = (kb / "wiki" / "log.md").read_text(encoding="utf-8")
    assert f" | duplicate_detected | {second.id} | duplicate | " in log


@pytest.mark.asyncio
async def test_ingest_persists_retryable_credential_failure_details(isolated_app):
    repo = ItemRepository()
    item = repo.create(
        "https://www.bilibili.com/video/BV1abc123DEF/",
        text=None,
        note=None,
        tags=["bilibili"],
        source_hint="bilibili",
    )
    processor = IngestProcessor(repo)
    processor.adapters.get = lambda platform: CredentialFailingAdapter()

    result = await processor.process(item.id)

    assert result.status == ItemStatus.failed.value
    assert result.raw_path
    assert "BILIBILI_COOKIE" in (result.error_message or "")
    assert result.error_type == "credential_required"
    assert result.error_retryable is True
    assert result.error_details is not None
    assert result.error_details["credential_status"] == "required"
    assert result.error_details["credential_env_vars"] == ["BILIBILI_COOKIE", "BILIBILI_COOKIE_FILE"]

    raw_path = Path(result.raw_path)
    failure = json.loads((raw_path / "failure.json").read_text(encoding="utf-8"))
    assert failure["error_type"] == "credential_required"
    assert failure["retryable"] is True
    assert failure["details"]["credential_status"] == "required"
    assert failure["details"]["credential_env_vars"] == ["BILIBILI_COOKIE", "BILIBILI_COOKIE_FILE"]

    metadata = json.loads((raw_path / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["status"] == "failed"
    assert metadata["error_type"] == "credential_required"
    assert metadata["retryable"] is True
    assert metadata["error_details"]["credential_status"] == "required"


@pytest.mark.asyncio
async def test_ingest_wechat_from_saved_html_payload_path(isolated_app):
    kb = isolated_app["knowledge_base"]
    repo = ItemRepository()
    item = repo.create(
        "https://mp.weixin.qq.com/s/exampleArticle",
        text=None,
        note=None,
        tags=["wechat"],
        source_hint="wechat_article",
        payload_path=Path("tests/fixtures/wechat_accessible_article.html").as_posix(),
    )
    processor = IngestProcessor(repo)

    result = await processor.process(item.id)

    assert result.status == ItemStatus.synced.value
    assert result.platform == "wechat_article"
    assert result.title == "微信公众号 P1.1 测试文章"
    raw_path = Path(result.raw_path)
    parsed = (raw_path / "parsed.json").read_text(encoding="utf-8")
    assert '"fetch_method": "saved_html"' in parsed
    assert (raw_path / "saved.html").exists()

    source_text = Path(result.source_page_path).read_text(encoding="utf-8")
    assert "微信公众号 P1.1 测试文章" in source_text
    assert "这是第一段正文" in source_text
