import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from app.adapters.base import AdapterError
from app.adapters.document import DocumentAdapter
from app.adapters.factory import AdapterFactory
from app.core.config import settings
from app.ingest.processor import IngestProcessor
from app.models.item import ItemStatus, Platform
from app.repositories.items import ItemRepository
from app.services.markitdown_converter import ConvertedDocument


class FakeConverter:
    name = "fake-markitdown"
    version = "test"

    def convert(self, path: Path) -> ConvertedDocument:
        return ConvertedDocument(
            markdown="# PDF Fixture\n\nConverted body.\n",
            text="Converted body.",
            metadata={"title": "PDF Fixture"},
        )


class FailingConverter:
    name = "fake-markitdown"
    version = "test"

    def convert(self, path: Path) -> ConvertedDocument:
        raise AdapterError("conversion exploded", retryable=False, error_type="document_conversion_failed")


class FakeFileDownloader:
    def __init__(self) -> None:
        self.urls: list[str] = []

    async def download(self, url: str, raw_dir: Path) -> Path:
        self.urls.append(url)
        target = raw_dir / "archive" / "downloaded.pdf"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"%PDF-1.7\nremote fixture")
        (raw_dir / "response_headers.json").write_text(
            json.dumps({"content-type": "application/pdf"}),
            encoding="utf-8",
        )
        return target


def test_adapter_factory_returns_document_adapter_for_pdf():
    adapter = AdapterFactory().get(Platform.pdf)

    assert isinstance(adapter, DocumentAdapter)


@pytest.mark.asyncio
async def test_ingest_local_pdf_payload_path(isolated_app, tmp_path):
    repo = ItemRepository()
    local_pdf = tmp_path / "local.pdf"
    local_pdf.write_bytes(b"%PDF-1.7\nlocal fixture")
    item = repo.create(None, text=None, note="local pdf", tags=["pdf"], payload_path=local_pdf.as_posix())
    processor = IngestProcessor(repo)
    processor.adapters.get = lambda platform: DocumentAdapter(converter=FakeConverter())

    result = await processor.process(item.id)

    assert result.status == ItemStatus.synced.value
    assert result.platform == "pdf"
    assert result.media_type == "pdf"
    assert result.title == "PDF Fixture"
    assert result.sync_status == "skipped"
    assert result.weknora_sync_status == "skipped"

    raw_path = Path(result.raw_path)
    assert (raw_path / "archive" / "local.pdf").exists()
    assert (raw_path / "content.md").read_text(encoding="utf-8").startswith("# PDF Fixture")
    metadata = json.loads((raw_path / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["platform"] == "pdf"
    assert metadata["original_file_name"] == "local.pdf"
    assert metadata["mime_type"] == "application/pdf"

    source_path = Path(result.source_page_path)
    _, fm_text, _ = source_path.read_text(encoding="utf-8").split("---", 2)
    fm = yaml.safe_load(fm_text)
    assert fm["platform"] == "pdf"
    assert fm["media_type"] == "pdf"
    assert fm["raw_sha256"] == result.raw_sha256


@pytest.mark.asyncio
async def test_ingest_pdf_url_downloads_before_document_conversion(isolated_app):
    repo = ItemRepository()
    item = repo.create("https://example.com/report.pdf", text=None, note=None, tags=["pdf"])
    downloader = FakeFileDownloader()
    processor = IngestProcessor(repo, file_downloader=downloader)
    processor.adapters.get = lambda platform: DocumentAdapter(converter=FakeConverter())

    result = await processor.process(item.id)

    assert result.status == ItemStatus.synced.value
    assert result.platform == "pdf"
    assert downloader.urls == ["https://example.com/report.pdf"]
    raw_path = Path(result.raw_path)
    parsed = json.loads((raw_path / "parsed.json").read_text(encoding="utf-8"))
    assert parsed["source_url"] == "https://example.com/report.pdf"
    assert parsed["raw_metadata"]["file_name"] == "downloaded.pdf"


@pytest.mark.asyncio
async def test_ingest_document_conversion_failure_writes_failure_json(isolated_app, tmp_path):
    repo = ItemRepository()
    local_pdf = tmp_path / "broken.pdf"
    local_pdf.write_bytes(b"%PDF-1.7\nbroken fixture")
    item = repo.create(None, text=None, note="broken pdf", tags=["pdf"], payload_path=local_pdf.as_posix())
    processor = IngestProcessor(repo)
    processor.adapters.get = lambda platform: DocumentAdapter(converter=FailingConverter())

    result = await processor.process(item.id)

    assert result.status == ItemStatus.failed.value
    assert result.error_message == "conversion exploded"
    raw_path = Path(result.raw_path)
    failure = json.loads((raw_path / "failure.json").read_text(encoding="utf-8"))
    assert failure["error_type"] == "document_conversion_failed"
    assert failure["retryable"] is False


@pytest.mark.asyncio
async def test_ingest_rejects_oversized_local_file(isolated_app, tmp_path, monkeypatch):
    repo = ItemRepository()
    local_pdf = tmp_path / "large.pdf"
    local_pdf.write_bytes(b"%PDF-1.7\nlarge fixture")
    monkeypatch.setattr(settings, "document_max_file_size_bytes", 4)
    item = repo.create(None, text=None, note="large pdf", tags=["pdf"], payload_path=local_pdf.as_posix())
    processor = IngestProcessor(repo)

    result = await processor.process(item.id)

    assert result.status == ItemStatus.failed.value
    assert "exceeds configured maximum" in result.error_message
    raw_path = Path(result.raw_path)
    assert not (raw_path / "archive" / "large.pdf").exists()
    failure = json.loads((raw_path / "failure.json").read_text(encoding="utf-8"))
    assert failure["error_type"] == "document_file_too_large"
