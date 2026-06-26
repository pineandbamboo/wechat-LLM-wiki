from pathlib import Path

import httpx
import pytest
import yaml

from app.adapters.base import AdapterError
from app.adapters.wechat_article.adapter import WeChatArticleAdapter


WECHAT_URL = "https://mp.weixin.qq.com/s/exampleArticle"


def read_frontmatter(markdown: str) -> dict:
    assert markdown.startswith("---")
    _, fm_text, _ = markdown.split("---", 2)
    return yaml.safe_load(fm_text)


def accessible_fixture() -> str:
    return Path("tests/fixtures/wechat_accessible_article.html").read_text(encoding="utf-8")


class BrowserFallbackAdapter(WeChatArticleAdapter):
    async def fetch_with_browser(self, url: str, raw_dir: Path):
        (raw_dir / "browser.html").write_text(accessible_fixture(), encoding="utf-8")
        parsed = self.parse_html(accessible_fixture(), source_url=url, final_url=url)
        parsed.raw_metadata["fetch_method"] = "test_browser_fallback"
        return parsed


class MultiStrategyAdapter(WeChatArticleAdapter):
    async def fetch_with_httpx(self, url: str, raw_dir: Path):
        parsed = self.parse_html(
            Path("tests/fixtures/wechat_verification.html").read_text(encoding="utf-8"),
            source_url=url,
            final_url=url,
        )
        parsed.raw_metadata["fetch_method"] = "test_httpx"
        return parsed

    async def fetch_with_browser(self, url: str, raw_dir: Path):
        raise AdapterError("ephemeral failed", retryable=False, error_type="ephemeral_failed")

    async def fetch_with_persistent_browser(self, url: str, raw_dir: Path):
        parsed = self.parse_html(accessible_fixture(), source_url=url, final_url=url)
        parsed.raw_metadata["fetch_method"] = "test_persistent"
        return parsed


def test_wechat_adapter_accepts_only_single_article_urls():
    adapter = WeChatArticleAdapter()

    assert adapter.can_handle("https://mp.weixin.qq.com/s/exampleArticle")
    assert adapter.can_handle("https://mp.weixin.qq.com/s?__biz=abc&mid=1&idx=1&sn=xyz")
    assert not adapter.can_handle("https://mp.weixin.qq.com/mp/profile_ext?action=home")
    assert not adapter.can_handle("https://example.com/s/exampleArticle")


def test_parse_accessible_wechat_article_extracts_metadata_markdown_images_and_hash():
    adapter = WeChatArticleAdapter()

    parsed = adapter.parse_html(accessible_fixture(), source_url=WECHAT_URL)

    assert parsed.title == "微信公众号 P1.1 测试文章"
    assert parsed.publisher == "测试公众号"
    assert parsed.author == "测试作者"
    assert parsed.published_at.isoformat() == "2026-06-25"
    assert parsed.source_url == WECHAT_URL
    assert parsed.canonical_source == WECHAT_URL
    assert parsed.raw_metadata["extraction_status"] == "success"
    assert parsed.raw_metadata["content_hash"]
    assert parsed.raw_metadata["image_hotlink_risk"] is True
    assert parsed.images[0].url == "https://mmbiz.qpic.cn/mmbiz_png/example/640?wx_fmt=png"
    assert parsed.images[0].alt == "架构图"

    frontmatter = read_frontmatter(parsed.markdown)
    assert frontmatter["source_type"] == "wechat_official_account"
    assert frontmatter["account_name"] == "测试公众号"
    assert frontmatter["author"] == "测试作者"
    assert frontmatter["publish_time"] == "2026年06月25日 09:30"
    assert frontmatter["source_url"] == WECHAT_URL
    assert frontmatter["content_hash"] == parsed.raw_metadata["content_hash"]

    assert "# 微信公众号 P1.1 测试文章" in parsed.markdown
    assert "这是第一段正文" in parsed.markdown
    assert "**加粗信息**" in parsed.markdown
    assert "[参考链接](https://example.com/ref)" in parsed.markdown
    assert "## 小标题" in parsed.markdown
    assert "> 引用内容应该保留。" in parsed.markdown
    assert "- 要点一" in parsed.markdown
    assert "| 字段 | 值 |" in parsed.markdown
    assert '```python\nprint("hello")\n```' in parsed.markdown
    assert "![架构图](https://mmbiz.qpic.cn/mmbiz_png/example/640?wx_fmt=png)" in parsed.markdown
    assert "window.__noise" not in parsed.markdown
    assert "阅读原文" not in parsed.markdown


def test_content_hash_is_stable_for_same_article_body():
    adapter = WeChatArticleAdapter()

    parsed_one = adapter.parse_html(accessible_fixture(), source_url=WECHAT_URL)
    parsed_two = adapter.parse_html(accessible_fixture(), source_url=WECHAT_URL)

    assert parsed_one.raw_metadata["content_hash"] == parsed_two.raw_metadata["content_hash"]


@pytest.mark.asyncio
async def test_fetch_accessible_wechat_article_writes_original_html(tmp_path):
    fixture = accessible_fixture()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=UTF-8"},
            text=fixture,
            request=request,
        )

    adapter = WeChatArticleAdapter(transport=httpx.MockTransport(handler))
    parsed = await adapter.fetch(WECHAT_URL, tmp_path)

    assert parsed.title == "微信公众号 P1.1 测试文章"
    assert (tmp_path / "original.html").read_text(encoding="utf-8") == fixture


@pytest.mark.asyncio
async def test_fetch_rejects_non_wechat_url_with_structured_error(tmp_path):
    adapter = WeChatArticleAdapter()

    with pytest.raises(AdapterError) as exc:
        await adapter.fetch("https://example.com/not-wechat", tmp_path)

    assert exc.value.error_type == "unsupported_url"
    assert exc.value.retryable is False


@pytest.mark.asyncio
async def test_fetch_access_failure_returns_structured_error_and_preserves_html(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="<html>missing</html>", request=request)

    adapter = WeChatArticleAdapter(transport=httpx.MockTransport(handler))

    with pytest.raises(AdapterError) as exc:
        await adapter.fetch(WECHAT_URL, tmp_path)

    assert exc.value.error_type == "article_not_found"
    assert exc.value.retryable is False
    assert (tmp_path / "original.html").exists()


def test_parse_missing_body_returns_structured_error():
    adapter = WeChatArticleAdapter()
    html = "<html><head><title>Missing</title></head><body><p>No article node</p></body></html>"

    with pytest.raises(AdapterError) as exc:
        adapter.parse_html(html, source_url=WECHAT_URL)

    assert exc.value.error_type == "body_extraction_failed"
    assert exc.value.retryable is False


def test_verification_page_stays_partial_blocked():
    adapter = WeChatArticleAdapter()
    fixture = Path("tests/fixtures/wechat_verification.html").read_text(encoding="utf-8")

    parsed = adapter.parse_html(
        fixture,
        source_url=WECHAT_URL,
        final_url="https://mp.weixin.qq.com/s/exampleArticle",
    )

    assert parsed.title == "微信文章访问受限：需要完成验证"
    assert parsed.raw_metadata["access_status"] == "blocked_by_verification"
    assert parsed.raw_metadata["extraction_status"] == "blocked"
    assert parsed.warnings == ["微信公众号返回验证或环境异常页面；未绕过验证，原文未成功解析。"]
    assert "微信公众号返回环境异常/验证页面" in parsed.markdown


@pytest.mark.asyncio
async def test_fetch_uses_browser_fallback_when_httpx_hits_verification(tmp_path):
    verification = Path("tests/fixtures/wechat_verification.html").read_text(encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=UTF-8"},
            text=verification,
            request=request,
        )

    adapter = BrowserFallbackAdapter(transport=httpx.MockTransport(handler), enable_browser_fallback=True)
    parsed = await adapter.fetch(WECHAT_URL, tmp_path)

    assert parsed.raw_metadata["fetch_method"] == "test_browser_fallback"
    assert parsed.raw_metadata["extraction_status"] == "success"
    assert parsed.raw_metadata["fetch_attempts"][0]["strategy"] == "httpx"
    assert parsed.raw_metadata["fetch_attempts"][0]["access_status"] == "blocked_by_verification"
    assert parsed.title == "微信公众号 P1.1 测试文章"
    assert (tmp_path / "original.html").exists()
    assert (tmp_path / "browser.html").exists()


@pytest.mark.asyncio
async def test_fetch_strategy_chain_can_continue_to_persistent_browser(tmp_path):
    adapter = MultiStrategyAdapter(fetch_strategies=["httpx", "playwright_ephemeral", "playwright_persistent"])

    parsed = await adapter.fetch(WECHAT_URL, tmp_path)

    assert parsed.raw_metadata["fetch_method"] == "test_persistent"
    assert parsed.raw_metadata["extraction_status"] == "success"
    assert parsed.raw_metadata["fetch_attempts"] == [
        {"strategy": "httpx", "status": "blocked", "access_status": "blocked_by_verification"},
        {"strategy": "playwright_ephemeral", "status": "error", "error_type": "ephemeral_failed", "message": "ephemeral failed"},
        {"strategy": "playwright_persistent", "status": "success"},
    ]


@pytest.mark.asyncio
async def test_fetch_from_saved_html_path(tmp_path):
    html_path = Path("tests/fixtures/wechat_accessible_article.html")
    adapter = WeChatArticleAdapter(fetch_strategies=[])

    parsed = await adapter.fetch_from_html_path(WECHAT_URL, html_path, tmp_path)

    assert parsed.raw_metadata["fetch_method"] == "saved_html"
    assert parsed.raw_metadata["saved_html_path"] == html_path.as_posix()
    assert parsed.title == "微信公众号 P1.1 测试文章"
    assert (tmp_path / "saved.html").exists()
