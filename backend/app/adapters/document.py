from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from app.adapters.base import AdapterError, BaseAdapter
from app.ingest.file_classifier import FileClassifier
from app.models.parsed import ParsedItem
from app.services.markitdown_converter import MarkItDownConverter
from app.utils.hash import sha256_text


class DocumentAdapter(BaseAdapter):
    platform = "document"

    def __init__(self, converter=None, file_classifier: FileClassifier | None = None) -> None:
        self.converter = converter or MarkItDownConverter()
        self.file_classifier = file_classifier or FileClassifier()

    def can_handle(self, url: str) -> bool:
        suffix = Path(urlparse(url).path).suffix.lower()
        return suffix in {".pdf", ".docx", ".pptx", ".xlsx", ".epub", ".csv", ".json", ".xml", ".zip"}

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        raise AdapterError(
            "DocumentAdapter only converts local RawPackage files; URL downloads must happen in the archive layer first.",
            retryable=False,
            error_type="document_direct_url_fetch_disabled",
        )

    async def convert_local(self, file_path: Path, raw_dir: Path, source_url: str | None = None) -> ParsedItem:
        if not file_path.exists() or not file_path.is_file():
            raise AdapterError(
                f"Document file does not exist: {file_path}",
                retryable=False,
                error_type="document_file_missing",
            )

        classification = self.file_classifier.classify_path(file_path)
        try:
            converted = self.converter.convert(file_path)
        except AdapterError:
            raise
        except Exception as exc:
            raise AdapterError(
                f"Document conversion failed: {exc}",
                retryable=False,
                error_type="document_conversion_failed",
            ) from exc

        markdown = (converted.markdown or "").strip()
        text = (converted.text or markdown).strip()
        if not markdown and not text:
            raise AdapterError(
                "Document conversion produced no text.",
                retryable=False,
                error_type="empty_document_conversion",
            )

        if not markdown:
            markdown = f"# {file_path.stem}\n\n{text}\n"
        else:
            markdown = markdown.rstrip() + "\n"

        title = (converted.metadata.get("title") if converted.metadata else None) or file_path.stem
        source = source_url or file_path.resolve().as_uri()
        content_hash = sha256_text(markdown)
        stat = file_path.stat()

        return ParsedItem(
            title=title,
            platform=classification.platform.value,
            source_url=source,
            canonical_source=source,
            collected_at=datetime.now(timezone.utc),
            media_type=classification.media_type.value,
            text=text,
            markdown=markdown,
            raw_metadata={
                "adapter_mode": "markitdown_local",
                "content_hash": content_hash,
                "converter": getattr(self.converter, "name", self.converter.__class__.__name__),
                "converter_version": getattr(self.converter, "version", None),
                "file_name": file_path.name,
                "file_size_bytes": stat.st_size,
                "mime_type": classification.mime_type,
                "extension": classification.extension,
            },
            warnings=list(converted.warnings),
        )
