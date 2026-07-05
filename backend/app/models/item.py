from datetime import datetime

from pydantic import BaseModel, Field

from app.compat import StrEnum
from app.models.input_event import InputEvent

class Platform(StrEnum):
    wechat_article = "wechat_article"
    bilibili = "bilibili"
    xiaohongshu = "xiaohongshu"
    douyin = "douyin"
    web = "web"
    pdf = "pdf"
    document = "document"
    note = "note"
    personal = "personal"
    unknown = "unknown"

class MediaType(StrEnum):
    article = "article"
    video = "video"
    image_text = "image_text"
    pdf = "pdf"
    document = "document"
    note = "note"
    unknown = "unknown"

class ItemStatus(StrEnum):
    received = "received"
    identified = "identified"
    classified = "classified"
    raw_package_created = "raw_package_created"
    archived = "archived"
    parsed = "parsed"
    transcribed = "transcribed"
    normalized = "normalized"
    hashed = "hashed"
    compiled = "compiled"
    source_compiled = "source_compiled"
    wiki_compiled = "wiki_compiled"
    questions_checked = "questions_checked"
    index_updated = "index_updated"
    log_written = "log_written"
    weknora_synced = "weknora_synced"
    synced = "synced"
    indexed = "indexed"
    skipped = "skipped"
    duplicate = "duplicate"
    unsupported = "unsupported"
    failed = "failed"

class CreateItemRequest(InputEvent):
    pass

class Item(BaseModel):
    id: str
    original_url: str | None = None
    normalized_url: str | None = None
    platform: str | None = None
    media_type: str | None = None
    title: str | None = None
    status: str
    note: str | None = None
    text: str | None = None
    payload_path: str | None = None
    source_hint: str | None = None
    tags: list[str] = Field(default_factory=list)
    raw_path: str | None = None
    raw_sha256: str | None = None
    source_page_path: str | None = None
    sync_status: str | None = None
    sync_detail: dict | None = None
    weknora_sync_status: str | None = None
    weknora_knowledge_id: str | None = None
    error_message: str | None = None
    error_type: str | None = None
    error_retryable: bool | None = None
    error_details: dict | None = None
    retry_count: int = 0
    created_at: datetime
    updated_at: datetime
