import pytest

from app.clients.weknora import WeKnoraClient


@pytest.mark.asyncio
async def test_weknora_disabled_is_skipped(isolated_app):
    result = await WeKnoraClient().create_manual_knowledge("Title", "# Title")

    assert result.status == "skipped"
    assert result.knowledge_id is None
