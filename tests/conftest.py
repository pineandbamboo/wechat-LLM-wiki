from collections.abc import Iterator

import pytest

from app.core.config import settings
from app.db import init_db


@pytest.fixture
def isolated_app(tmp_path, monkeypatch) -> Iterator[dict]:
    knowledge_base = tmp_path / "knowledge-base"
    database = tmp_path / "app.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{database}")
    monkeypatch.setattr(settings, "knowledge_base_root", knowledge_base)
    monkeypatch.setattr(settings, "weknora_base_url", "")
    monkeypatch.setattr(settings, "weknora_api_key", "")
    monkeypatch.setattr(settings, "weknora_knowledge_base_id", "")
    monkeypatch.setattr(settings, "sync_sinks", "")
    monkeypatch.setattr(settings, "digest_provider", "null")
    init_db()
    yield {"knowledge_base": knowledge_base, "database": database}
