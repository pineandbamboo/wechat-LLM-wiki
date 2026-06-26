from pydantic import BaseModel, Field, HttpUrl


class InputEvent(BaseModel):
    url: HttpUrl | None = None
    text: str | None = None
    payload_path: str | None = None
    note: str | None = None
    tags: list[str] = Field(default_factory=list)
    source_hint: str | None = None
    process_now: bool = True
