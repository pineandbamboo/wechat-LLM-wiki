from dataclasses import dataclass
from pathlib import Path

import yaml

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
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".txt": "text/plain",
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

        if suffix in {".md", ".markdown"} or mime_type == "text/markdown":
            platform = Platform.personal if _is_personal_markdown(path) else Platform.note
            return FileClassification(
                platform=platform,
                media_type=MediaType.note,
                mime_type="text/markdown",
                extension=suffix or ".md",
            )

        if suffix == ".txt" or mime_type == "text/plain":
            return FileClassification(
                platform=Platform.note,
                media_type=MediaType.note,
                mime_type="text/plain",
                extension=suffix or ".txt",
            )

        inferred_mime = mime_type or MIME_BY_EXTENSION.get(suffix) or "application/octet-stream"
        extension = suffix or ""
        return FileClassification(
            platform=Platform.document,
            media_type=MediaType.document,
            mime_type=inferred_mime,
            extension=extension,
        )


def _is_personal_markdown(path: Path) -> bool:
    if not path.exists() or not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")[:4096]
    except OSError:
        return False
    if not text.startswith("---"):
        return False
    parts = text.split("---", 2)
    if len(parts) != 3:
        return False
    try:
        data = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError:
        return False
    return data.get("type") == "personal-writing"
