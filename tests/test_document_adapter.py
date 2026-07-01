from app.adapters.base import AdapterError
from app.adapters.document import DocumentAdapter
from app.services.markitdown_converter import ConvertedDocument

import pytest


class FakeConverter:
    name = "fake-markitdown"
    version = "test"

    def __init__(self, result: ConvertedDocument | None = None, exc: Exception | None = None) -> None:
        self.result = result or ConvertedDocument(markdown="# Fixture PDF\n\nHello PDF\n", text="Hello PDF")
        self.exc = exc
        self.paths = []

    def convert(self, path):
        self.paths.append(path)
        if self.exc:
            raise self.exc
        return self.result


@pytest.mark.asyncio
async def test_document_adapter_converts_local_pdf_to_parsed_item(tmp_path):
    file_path = tmp_path / "fixture.pdf"
    file_path.write_bytes(b"%PDF-1.7\nfixture")
    converter = FakeConverter(
        ConvertedDocument(
            markdown="# Converted Title\n\nBody text\n",
            text="Body text",
            metadata={"title": "Converted Title"},
        )
    )
    adapter = DocumentAdapter(converter=converter)

    parsed = await adapter.convert_local(file_path, tmp_path, source_url="https://example.com/fixture.pdf")

    assert converter.paths == [file_path]
    assert parsed.title == "Converted Title"
    assert parsed.platform == "pdf"
    assert parsed.media_type == "pdf"
    assert parsed.source_url == "https://example.com/fixture.pdf"
    assert parsed.canonical_source == "https://example.com/fixture.pdf"
    assert parsed.markdown == "# Converted Title\n\nBody text\n"
    assert parsed.raw_metadata["converter"] == "fake-markitdown"
    assert parsed.raw_metadata["converter_version"] == "test"
    assert parsed.raw_metadata["file_name"] == "fixture.pdf"
    assert parsed.raw_metadata["mime_type"] == "application/pdf"
    assert parsed.raw_metadata["content_hash"]


@pytest.mark.asyncio
async def test_document_adapter_rejects_empty_conversion(tmp_path):
    file_path = tmp_path / "empty.pdf"
    file_path.write_bytes(b"%PDF-1.7\nfixture")
    adapter = DocumentAdapter(converter=FakeConverter(ConvertedDocument(markdown="", text="")))

    with pytest.raises(AdapterError) as excinfo:
        await adapter.convert_local(file_path, tmp_path)

    assert excinfo.value.error_type == "empty_document_conversion"
