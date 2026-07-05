import sqlite3
from pathlib import Path
from app.core.config import settings

ITEM_COLUMNS: dict[str, str] = {
    "id": "TEXT PRIMARY KEY",
    "original_url": "TEXT",
    "normalized_url": "TEXT",
    "platform": "TEXT",
    "media_type": "TEXT",
    "title": "TEXT",
    "status": "TEXT NOT NULL",
    "note": "TEXT",
    "text": "TEXT",
    "payload_path": "TEXT",
    "source_hint": "TEXT",
    "tags_json": "TEXT NOT NULL DEFAULT '[]'",
    "raw_path": "TEXT",
    "raw_sha256": "TEXT",
    "source_page_path": "TEXT",
    "sync_status": "TEXT",
    "sync_detail_json": "TEXT",
    "weknora_sync_status": "TEXT",
    "weknora_knowledge_id": "TEXT",
    "error_message": "TEXT",
    "error_type": "TEXT",
    "error_retryable": "INTEGER",
    "error_details_json": "TEXT",
    "retry_count": "INTEGER NOT NULL DEFAULT 0",
    "created_at": "TEXT NOT NULL",
    "updated_at": "TEXT NOT NULL",
}

def _sqlite_path() -> Path:
    url = settings.database_url
    if not url.startswith("sqlite:///"):
        raise ValueError("MVP only supports sqlite:/// DATABASE_URL")
    path = Path(url.replace("sqlite:///", ""))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path

def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(_sqlite_path())
    conn.row_factory = sqlite3.Row
    return conn

def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS items ("
            + ", ".join(f"{name} {definition}" for name, definition in ITEM_COLUMNS.items())
            + ")"
        )
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(items)").fetchall()}
        for name, definition in ITEM_COLUMNS.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE items ADD COLUMN {name} {definition}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_items_status ON items(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_items_normalized_url ON items(normalized_url)")
