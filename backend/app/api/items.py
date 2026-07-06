from fastapi import APIRouter, HTTPException, Request
from app.models.item import CreateItemRequest, Item
from app.repositories.items import ItemRepository
from app.ingest.processor import IngestProcessor

router = APIRouter(prefix="/items", tags=["items"])
ingest_router = APIRouter(tags=["ingest"])
repo = ItemRepository()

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
