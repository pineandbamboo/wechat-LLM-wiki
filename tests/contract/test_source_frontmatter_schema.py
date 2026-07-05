from datetime import datetime, timezone

import yaml

from app.models.item import Item
from app.models.parsed import ParsedItem
from app.wiki.compiler import WikiCompiler


REQUIRED_SOURCE_FRONTMATTER_FIELDS = {
    "type",
    "title",
    "platform",
    "source_url",
    "collected_at",
    "raw_sha256",
    "raw_package_path",
    "processed",
    "sync_status",
    "sync_targets",
    "weknora_sync_status",
}


def read_frontmatter(markdown: str) -> dict:
    assert markdown.startswith("---")
    _, fm_text, _ = markdown.split("---", 2)
    return yaml.safe_load(fm_text)


def test_source_frontmatter_required_fields_are_present(isolated_app):
    kb = isolated_app["knowledge_base"]
    compiler = WikiCompiler(root=kb)
    item = Item(
        id="contract-item",
        original_url="https://example.test/source",
        normalized_url="https://example.test/source",
        platform="web",
        status="normalized",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    parsed = ParsedItem(
        title="Contract Source",
        platform="web",
        source_url="https://example.test/source",
        canonical_source="https://example.test/source",
        collected_at=datetime.now(timezone.utc),
        markdown="# Contract Source\n\nBody",
    )

    path = compiler.compile_source(item, parsed, kb / "raw" / "web" / "contract-pkg", "rawhash")
    frontmatter = read_frontmatter(path.read_text(encoding="utf-8"))

    assert REQUIRED_SOURCE_FRONTMATTER_FIELDS.issubset(frontmatter.keys())
    assert frontmatter["type"] == "source"
    assert frontmatter["title"] == "Contract Source"
    assert frontmatter["platform"] == "web"
    assert frontmatter["source_url"] == "https://example.test/source"
    assert frontmatter["raw_sha256"] == "rawhash"
    assert frontmatter["raw_package_path"].endswith("raw/web/contract-pkg")
    assert frontmatter["processed"] is True
    assert frontmatter["sync_status"] == "pending"
    assert frontmatter["sync_targets"] == []
    assert frontmatter["weknora_sync_status"] == "pending"
