import base64
import binascii
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.config import settings
from app.models.item import CreateItemRequest, Item
from app.repositories.items import ItemRepository
from app.ingest.processor import IngestProcessor

router = APIRouter(prefix="/items", tags=["items"])
ingest_router = APIRouter(tags=["ingest"])
repo = ItemRepository()
UPLOAD_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class UploadIngestRequest(BaseModel):
    filename: str
    content_base64: str
    note: str | None = None
    tags: list[str] = Field(default_factory=list)
    source_hint: str | None = None
    process_now: bool = True

def _processor_for(request: Request) -> IngestProcessor:
    factory = getattr(request.app.state, "ingest_processor_factory", None)
    if factory is not None:
        return factory(repo)
    adapter_factory = getattr(request.app.state, "adapter_factory", None)
    return IngestProcessor(repo, adapters=adapter_factory)

async def _create_item(request: Request, payload: CreateItemRequest) -> Item:
    if not payload.url and not payload.text and not payload.payload_path:
        raise HTTPException(status_code=400, detail="Either url, text, or payload_path is required")
    item = repo.create(
        str(payload.url) if payload.url else None,
        payload.text,
        payload.note,
        payload.tags,
        payload.source_hint,
        payload.payload_path,
    )
    if payload.process_now:
        processor = _processor_for(request)
        item = await processor.process(item.id)
    return item

@ingest_router.post("/ingest", response_model=Item)
async def ingest_item(request: Request, payload: CreateItemRequest) -> Item:
    return await _create_item(request, payload)


@ingest_router.post("/ingest/upload", response_model=Item)
async def ingest_uploaded_file(request: Request, payload: UploadIngestRequest) -> Item:
    content = _decode_upload(payload.content_base64)
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(content) > settings.document_max_file_size_bytes:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds configured document size limit")

    upload_dir = _upload_staging_dir()
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = _safe_upload_filename(payload.filename)
    target = upload_dir / f"{uuid.uuid4().hex}-{filename}"
    target.write_bytes(content)

    item_payload = CreateItemRequest(
        payload_path=target.as_posix(),
        note=payload.note,
        tags=payload.tags,
        source_hint=payload.source_hint,
        process_now=payload.process_now,
    )
    return await _create_item(request, item_payload)

@router.post("", response_model=Item)
async def create_item(request: Request, payload: CreateItemRequest) -> Item:
    return await _create_item(request, payload)

@router.get("", response_model=list[Item])
def list_items(status: str | None = None, limit: int = 50) -> list[Item]:
    return repo.list(status=status, limit=max(1, min(limit, 200)))

@router.get("/{item_id}", response_model=Item)
def get_item(item_id: str) -> Item:
    try:
        return repo.get(item_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Item not found")

@router.delete("/{item_id}")
def delete_item(item_id: str) -> dict:
    """Delete the ingest record only. Raw packages and wiki source pages
    stay on disk; duplicates and failed experiments can be cleaned from
    the list without losing any archived knowledge."""
    try:
        repo.delete(item_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"status": "deleted", "id": item_id, "note": "raw/wiki files kept"}

@router.post("/{item_id}/process", response_model=Item)
async def process_item(request: Request, item_id: str) -> Item:
    try:
        repo.get(item_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Item not found")
    processor = _processor_for(request)
    return await processor.process(item_id)


def _decode_upload(content_base64: str) -> bytes:
    payload = content_base64.strip()
    if payload.startswith("data:") and "," in payload:
        payload = payload.split(",", 1)[1]
    try:
        return base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Uploaded file content is not valid base64") from exc


def _safe_upload_filename(filename: str) -> str:
    name = UPLOAD_NAME_RE.sub("-", Path(filename).name.strip()).strip(".-")
    return (name or "upload.bin")[:160]


def _upload_staging_dir() -> Path:
    database_url = settings.database_url
    if database_url.startswith("sqlite:///"):
        database_path = Path(database_url.removeprefix("sqlite:///")).expanduser()
        return database_path.parent / "uploads"
    return settings.knowledge_base_root.parent / "uploads"
