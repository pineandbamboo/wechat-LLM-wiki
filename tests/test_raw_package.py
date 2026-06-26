import json
from datetime import datetime, timezone

import pytest

from app.ingest.raw_package import RawPackageManager
from app.models.item import Item, Platform
from app.models.parsed import ParsedItem


def test_raw_package_creation_and_hash_metadata(isolated_app):
    item = Item(
        id="12345678-0000-0000-0000-000000000000",
        original_url="https://example.com/a",
        normalized_url="https://example.com/a",
        status="received",
        note="note",
        tags=["tag"],
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    parsed = ParsedItem(
        title="Example Title",
        platform="web",
        source_url="https://example.com/a",
        canonical_source="https://example.com/a",
        collected_at=datetime.now(timezone.utc),
        markdown="# Example Title\n\nBody",
        raw_metadata={"content_hash": "content-hash-123"},
        warnings=["image hotlink risk"],
    )
    manager = RawPackageManager()

    pkg = manager.create(item, Platform.web)
    manager.save_parsed(pkg, parsed)
    raw_sha = pkg.hash()
    manager.finalize(pkg, raw_sha)

    assert (pkg.path / "metadata.json").exists()
    assert (pkg.path / "content.md").read_text(encoding="utf-8").startswith("# Example Title")
    assert (pkg.path / "raw_url.txt").read_text(encoding="utf-8").strip() == "https://example.com/a"

    metadata = json.loads((pkg.path / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["raw_sha256"] == raw_sha
    assert metadata["platform"] == "web"
    assert metadata["content_hash"] == "content-hash-123"
    assert metadata["parsing_status"] == "partial"
    assert metadata["warnings"] == ["image hotlink risk"]

    with pytest.raises(FileExistsError):
        pkg.write_text("content.md", "overwrite")
