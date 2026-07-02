from datetime import datetime, timezone
from pathlib import Path

from app.adapters.base import AdapterError, BaseAdapter
from app.digest.input import parse_markdown_document
from app.models.item import Platform
from app.models.parsed import ParsedItem
from app.utils.hash import sha256_text


class NoteAdapter(BaseAdapter):
    platform = "note"

    def can_handle(self, url: str) -> bool:
        return False

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        raise AdapterError(
            "NoteAdapter handles local Markdown/text payloads, not URLs.",
            retryable=False,
            error_type="note_direct_url_fetch_disabled",
        )

    async def convert_local(self, file_path: Path, raw_dir: Path, source_url: str | None = None) -> ParsedItem:
        text = file_path.read_text(encoding="utf-8")
        doc = parse_markdown_document(text)
        source_type = str(doc.frontmatter.get("type") or "note")
        is_personal = source_type == "personal-writing"
        body = doc.body.strip()
        title = doc.title or file_path.stem
        markdown = body if body.startswith("#") else f"# {title}\n\n{body}\n"
        markdown = markdown.rstrip() + "\n"
        platform = Platform.personal.value if is_personal else Platform.note.value
        source = source_url or file_path.resolve().as_uri()
        return ParsedItem(
            title=title,
            platform=platform,
            source_url=source,
            canonical_source=source,
            collected_at=datetime.now(timezone.utc),
            media_type="note",
            text=_plain_text(markdown),
            markdown=markdown,
            raw_metadata={
                "adapter_mode": "markdown_local",
                "content_hash": sha256_text(markdown),
                "file_name": file_path.name,
                "file_size_bytes": file_path.stat().st_size,
                "mime_type": "text/markdown",
                "extension": file_path.suffix.lower(),
                "source_type": source_type,
            },
        )

    async def convert_text(self, text: str, raw_dir: Path, *, note: str | None = None) -> ParsedItem:
        content = (text or "").strip()
        title = _title_from_text(content)
        markdown = f"# {title}\n\n{content}\n"
        source = f"note://{sha256_text(content)[:12]}"
        return ParsedItem(
            title=title,
            platform=Platform.note.value,
            source_url=source,
            canonical_source=source,
            collected_at=datetime.now(timezone.utc),
            media_type="note",
            text=content,
            markdown=markdown,
            raw_metadata={
                "adapter_mode": "text_input",
                "content_hash": sha256_text(markdown),
                "source_type": "note",
                "user_note": note,
            },
        )


def _title_from_text(text: str) -> str:
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "Untitled Note")
    return first_line[:80]


def _plain_text(markdown: str) -> str:
    lines = []
    for line in markdown.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped)
    return "\n".join(lines)
