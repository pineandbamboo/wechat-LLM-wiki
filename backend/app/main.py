from fastapi import FastAPI

from app.api.items import ingest_router, router as items_router
from app.api.health import router as health_router
from app.db import init_db

app = FastAPI(title="WeChat to LLM Wiki Ingestor", version="0.2.0")

@app.on_event("startup")
def on_startup() -> None:
    init_db()

app.include_router(health_router, prefix="/api/v1")
app.include_router(items_router, prefix="/api/v1")
app.include_router(ingest_router, prefix="/api/v1")
app.include_router(health_router)
app.include_router(items_router)
app.include_router(ingest_router)
