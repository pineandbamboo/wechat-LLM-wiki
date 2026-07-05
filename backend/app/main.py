import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.items import ingest_router, router as items_router
from app.db import init_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # No-op if the embedding process (e.g. uvicorn) already configured logging.
    logging.basicConfig(level=logging.INFO)
    init_db()
    logger.info("database initialized")
    yield


app = FastAPI(title="WeChat to LLM Wiki Ingestor", version="0.2.0", lifespan=lifespan)

app.include_router(health_router, prefix="/api/v1")
app.include_router(items_router, prefix="/api/v1")
app.include_router(ingest_router, prefix="/api/v1")
app.include_router(health_router)
app.include_router(items_router)
app.include_router(ingest_router)
