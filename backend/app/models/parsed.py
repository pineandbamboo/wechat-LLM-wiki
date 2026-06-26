from datetime import datetime, date
from pydantic import BaseModel, Field

class AssetRef(BaseModel):
    url: str | None = None
    local_path: str | None = None
    alt: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None

class ParsedItem(BaseModel):
    title: str
    platform: str
    source_url: str
    canonical_source: str
    author: str | None = None
    publisher: str | None = None
    published_at: date | None = None
    collected_at: datetime
    language: str = "zh-CN"
    media_type: str = "article"
    text: str | None = None
    markdown: str | None = None
    summary_hint: str | None = None
    images: list[AssetRef] = Field(default_factory=list)
    videos: list[AssetRef] = Field(default_factory=list)
    audios: list[AssetRef] = Field(default_factory=list)
    transcript: str | None = None
    raw_metadata: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
