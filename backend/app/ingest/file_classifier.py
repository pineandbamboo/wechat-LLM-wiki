from dataclasses import dataclass
from pathlib import Path

from app.models.item import MediaType, Platform


PDF_MAGIC = b"%PDF-"

MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".epub": "application/epub+zip",
    ".csv": "text/csv",
    ".json": "application/json",
    ".xml": "application/xml",
    ".zip": "application/zip",
}


@dataclass(frozen=True)
class FileClassification:
    platform: Platform
    media_type: MediaType
    mime_type: str
    extension: str


class FileClassifier:
    def classify_path(self, path: Path, mime_type: str | None = None) -> FileClassification:
        suffix = path.suffix.lower()
        sample = b""
        if path.exists() and path.is_file():
            with path.open("rb") as f:
                sample = f.read(8)

        if sample.startswith(PDF_MAGIC) or suffix == ".pdf" or mime_type == "application/pdf":
            return FileClassification(
                platform=Platform.pdf,
                media_type=MediaType.pdf,
                mime_type="application/pdf",
                extension=".pdf",
            )

        inferred_mime = mime_type or MIME_BY_EXTENSION.get(suffix) or "application/octet-stream"
        extension = suffix or ""
        return FileClassification(
            platform=Platform.document,
            media_type=MediaType.document,
            mime_type=inferred_mime,
            extension=extension,
        )
