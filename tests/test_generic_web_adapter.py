from pathlib import Path

import httpx
import pytest

from app.adapters.generic_web import GenericWebAdapter


@pytest.mark.asyncio
async def test_wechat_verification_page_is_not_treated_as_successful_article(tmp_path):
    fixture = Path("tests/fixtures/wechat_verification.html").read_text(encoding="utf-8")
    source_url = "https://mp.weixin.qq.com/s/xJNGxcKlLR7g4rjr9KubhQ"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=UTF-8"},
            text=fixture,
            request=request,
        )

    adapter = GenericWebAdapter(transport=httpx.MockTransport(handler))
    parsed = await adapter.fetch(source_url, tmp_path)

    assert parsed.title == "微信文章访问受限：需要完成验证"
    assert parsed.source_url == source_url
    assert parsed.canonical_source == source_url
    assert parsed.raw_metadata["access_status"] == "blocked_by_verification"
    assert parsed.warnings == ["微信公众号返回验证或环境异常页面；未绕过验证，原文未成功解析。"]
    assert "微信公众号返回环境异常/验证页面" in parsed.markdown
    assert "环境异常" in parsed.markdown
    assert (tmp_path / "original.html").exists()
