import json
from pathlib import Path

import pytest
import yaml

from app.ingest.file_classifier import FileClassifier
from app.ingest.processor import IngestProcessor
from app.models.item import ItemStatus, MediaType, Platform
from app.repositories.items import ItemRepository


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    _, fm_text, _ = text.split("---", 2)
    return yaml.safe_load(fm_text)


def test_file_classifier_detects_markdown_note(tmp_path):
    path = tmp_path / "note.md"
    path.write_text("# Note\n\nBody.", encoding="utf-8")

    result = FileClassifier().classify_path(path)

    assert result.platform == Platform.note
    assert result.media_type == MediaType.note
    assert result.mime_type == "text/markdown"
    assert result.extension == ".md"


def test_file_classifier_detects_personal_markdown_frontmatter(tmp_path):
    path = tmp_path / "position.md"
    path.write_text("---\ntype: personal-writing\n---\n# Position\n\nBody.", encoding="utf-8")

    result = FileClassifier().classify_path(path)

    assert result.platform == Platform.personal
    assert result.media_type == MediaType.note
    assert result.mime_type == "text/markdown"


@pytest.mark.asyncio
async def test_ingest_local_markdown_note_creates_raw_package_source_and_skipped_digest(isolated_app, tmp_path):
    repo = ItemRepository()
    markdown = tmp_path / "meeting-note.md"
    markdown.write_text("# Meeting Note\n\nA local markdown insight.", encoding="utf-8")
    item = repo.create(None, text=None, note="user remark", tags=["notes"], payload_path=markdown.as_posix())

    result = await IngestProcessor(repo).process(item.id)

    assert result.status == ItemStatus.synced.value
    assert result.platform == "note"
    assert result.media_type == "note"
    assert result.title == "Meeting Note"
    assert result.sync_status == "skipped"
    assert result.weknora_sync_status == "skipped"

    raw_path = Path(result.raw_path)
    metadata = json.loads((raw_path / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["platform"] == "note"
    assert metadata["note"] == "user remark"
    assert (raw_path / "archive" / "meeting-note.md").exists()
    assert "A local markdown insight." in (raw_path / "content.md").read_text(encoding="utf-8")

    fm = _frontmatter(Path(result.source_page_path))
    assert fm["platform"] == "note"
    assert fm["digest_status"] == "skipped"
    assert fm["digest_model"] == "null"


@pytest.mark.asyncio
async def test_ingest_personal_markdown_keeps_personal_source_type(isolated_app, tmp_path):
    repo = ItemRepository()
    markdown = tmp_path / "position.md"
    markdown.write_text(
        "---\ntype: personal-writing\n---\n# My Position\n\nI prefer a narrow claim.",
        encoding="utf-8",
    )
    item = repo.create(None, text=None, note=None, tags=[], payload_path=markdown.as_posix())

    result = await IngestProcessor(repo).process(item.id)

    assert result.status == ItemStatus.synced.value
    assert result.platform == "personal"
    fm = _frontmatter(Path(result.source_page_path))
    assert fm["platform"] == "personal"
    assert fm["source_type"] == "personal-writing"
    assert "personal-writing" in fm["tags"]


@pytest.mark.asyncio
async def test_ingest_api_text_uses_text_as_content_and_note_as_remark(isolated_app):
    repo = ItemRepository()
    item = repo.create(None, text="Plain text content.", note="user remark", tags=["text"])

    result = await IngestProcessor(repo).process(item.id)

    assert result.status == ItemStatus.synced.value
    assert result.platform == "note"
    assert result.title == "Plain text content."

    raw_path = Path(result.raw_path)
    metadata = json.loads((raw_path / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["note"] == "user remark"
    assert metadata["text_input_stored"] is True
    assert "Plain text content." in (raw_path / "content.md").read_text(encoding="utf-8")
    assert "user remark" not in (raw_path / "content.md").read_text(encoding="utf-8")
