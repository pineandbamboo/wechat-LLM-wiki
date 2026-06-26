import os

import pytest

from app.adapters.wechat_article.adapter import WeChatArticleAdapter


@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("WECHAT_LIVE_URL"), reason="Set WECHAT_LIVE_URL to run live WeChat article extraction.")
async def test_live_wechat_article_extraction(tmp_path):
    url = os.environ["WECHAT_LIVE_URL"]
    adapter = WeChatArticleAdapter()

    parsed = await adapter.fetch(url, tmp_path)

    assert parsed.source_url == url
    assert parsed.title
    assert parsed.markdown
    assert parsed.raw_metadata["extraction_status"] in {"success", "blocked"}
