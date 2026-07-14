import yaml
from datetime import datetime, timezone

from app.models.item import Item
from app.models.parsed import ParsedItem
from app.wiki.compiler import WikiCompiler
from scripts.wiki_lint import collect_issues


def _frontmatter(path):
    text = path.read_text(encoding="utf-8")
    _, fm_text, _ = text.split("---", 2)
    return yaml.safe_load(fm_text)


def test_wiki_source_page_generation(isolated_app):
    kb = isolated_app["knowledge_base"]
    compiler = WikiCompiler(root=kb)
    item = Item(
        id="item-1",
        original_url="https://example.com/a",
        normalized_url="https://example.com/a",
        platform="web",
        status="normalized",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    parsed = ParsedItem(
        title="Example Source",
        platform="web",
        source_url="https://example.com/a",
        canonical_source="https://example.com/a",
        collected_at=datetime.now(timezone.utc),
        markdown="# Example Source\n\nUseful content.",
    )

    source = compiler.compile_source(item, parsed, kb / "raw" / "web" / "pkg", "abc123")

    fm = _frontmatter(source)
    assert fm["type"] == "source"
    assert fm["title"] == "Example Source"
    assert fm["platform"] == "web"
    assert fm["source_url"] == "https://example.com/a"
    assert fm["raw_sha256"] == "abc123"
    assert fm["raw_package_path"].endswith("raw/web/pkg")
    assert fm["processed"] is True
    assert fm["sync_status"] == "pending"
    assert fm["sync_targets"] == []
    assert fm["weknora_sync_status"] == "pending"
    assert "- [[example-source|Example Source]]" in (kb / "wiki" / "index.md").read_text(encoding="utf-8")

    compiler.update_weknora_status(source, "skipped")
    assert _frontmatter(source)["weknora_sync_status"] == "skipped"
    assert _frontmatter(source)["sync_status"] == "skipped"

    compiler.append_log("ingest", "item-1", "synced", "ok")
    assert " | ingest | item-1 | synced | ok" in (kb / "wiki" / "log.md").read_text(encoding="utf-8")


def test_source_page_with_adapter_warning_is_partial(isolated_app):
    kb = isolated_app["knowledge_base"]
    compiler = WikiCompiler(root=kb)
    item = Item(
        id="item-warning",
        original_url="https://mp.weixin.qq.com/s/example",
        normalized_url="https://mp.weixin.qq.com/s/example",
        platform="web",
        status="normalized",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    warning = "微信公众号返回验证或环境异常页面；未绕过验证，原文未成功解析。"
    parsed = ParsedItem(
        title="微信文章访问受限：需要完成验证",
        platform="web",
        source_url="https://mp.weixin.qq.com/s/example",
        canonical_source="https://mp.weixin.qq.com/s/example",
        collected_at=datetime.now(timezone.utc),
        markdown="# 微信文章访问受限：需要完成验证\n\n环境异常",
        warnings=[warning],
    )

    source = compiler.compile_source(item, parsed, kb / "raw" / "web" / "wechat-warning", "def456")
    text = source.read_text(encoding="utf-8")

    assert _frontmatter(source)["parsing_status"] == "partial"
    assert f"- {warning}" in text


def test_compile_source_keeps_legacy_weknora_status_keyword(isolated_app):
    kb = isolated_app["knowledge_base"]
    compiler = WikiCompiler(root=kb)
    item = Item(
        id="item-legacy",
        original_url="https://example.com/legacy",
        normalized_url="https://example.com/legacy",
        platform="web",
        status="normalized",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    parsed = ParsedItem(
        title="Legacy Sync Source",
        platform="web",
        source_url="https://example.com/legacy",
        canonical_source="https://example.com/legacy",
        collected_at=datetime.now(timezone.utc),
        markdown="# Legacy Sync Source\n\nUseful content.",
    )

    source = compiler.compile_source(item, parsed, kb / "raw" / "web" / "legacy", "rawhash", weknora_status="skipped")

    fm = _frontmatter(source)
    assert fm["sync_status"] == "skipped"
    assert fm["weknora_sync_status"] == "skipped"


def test_source_page_uses_adapter_content_hash_for_dedup_lookup(isolated_app):
    kb = isolated_app["knowledge_base"]
    compiler = WikiCompiler(root=kb)
    item = Item(
        id="item-hash",
        original_url="https://mp.weixin.qq.com/s/hash",
        normalized_url="https://mp.weixin.qq.com/s/hash",
        platform="wechat_article",
        status="normalized",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    parsed = ParsedItem(
        title="Hashed Source",
        platform="wechat_article",
        source_url="https://mp.weixin.qq.com/s/hash",
        canonical_source="https://mp.weixin.qq.com/s/hash",
        collected_at=datetime.now(timezone.utc),
        markdown="# Hashed Source\n\nBody",
        raw_metadata={"content_hash": "stable-body-hash"},
    )

    source = compiler.compile_source(item, parsed, kb / "raw" / "wechat_article" / "pkg", "rawhash")

    assert _frontmatter(source)["content_sha256"] == "stable-body-hash"
    assert compiler.find_source_by_content_hash("stable-body-hash") == source
    assert compiler.find_source_by_content_hash("missing") is None


def test_compiler_scaffold_lints_clean_after_first_source(isolated_app):
    kb = isolated_app["knowledge_base"]
    raw_dir = kb / "raw" / "note" / "pkg"
    raw_dir.mkdir(parents=True)
    compiler = WikiCompiler(root=kb)
    item = Item(
        id="item-lint-clean",
        original_url=None,
        normalized_url=None,
        platform="note",
        status="normalized",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    parsed = ParsedItem(
        title="Lint Clean Source",
        platform="note",
        source_url="note://lint-clean",
        canonical_source="note://lint-clean",
        collected_at=datetime.now(timezone.utc),
        markdown="# Lint Clean Source\n\nThis source has enough content for lint.",
    )

    compiler.compile_source(item, parsed, raw_dir, "rawhash")

    _, issues = collect_issues(kb)
    assert issues == []
