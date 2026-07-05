import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api.health import router as health_router
from app.api.items import ingest_router, router as items_router
from app.api.wiki import router as wiki_router
from app.db import init_db

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # No-op if the embedding process (e.g. uvicorn) already configured logging.
    logging.basicConfig(level=logging.INFO)
    init_db()
    logger.info("database initialized")
    yield


app = FastAPI(title="WeChat to LLM Wiki Ingestor", version="0.3.0", lifespan=lifespan)

# The bundled UI is same-origin; CORS is for local dev setups (e.g. a Vite
# frontend or tools on another port). Local tool, no credentials involved.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(items_router, prefix="/api/v1")
app.include_router(ingest_router, prefix="/api/v1")
app.include_router(wiki_router, prefix="/api/v1")
app.include_router(health_router)
app.include_router(items_router)
app.include_router(ingest_router)
app.include_router(wiki_router)


@app.get("/", include_in_schema=False)
def ui_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
