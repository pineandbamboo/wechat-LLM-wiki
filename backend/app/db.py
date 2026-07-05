import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator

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

@contextmanager
def db_conn() -> Iterator[sqlite3.Connection]:
    """Connection that commits on success and always closes.

    ``sqlite3.Connection`` as a context manager only manages the transaction;
    it never closes the connection, which leaks file handles in a long-running
    server. This wrapper does both.
    """
    with closing(get_conn()) as conn:
        with conn:
            yield conn

def _addable_definition(definition: str) -> str:
    """Relax a column definition so SQLite ALTER TABLE ADD COLUMN accepts it.

    SQLite cannot add PRIMARY KEY columns, nor NOT NULL columns without a
    default, to an existing table. Legacy databases missing such columns
    would otherwise break the startup migration.
    """
    relaxed = re.sub(r"\s+PRIMARY\s+KEY", "", definition, flags=re.IGNORECASE)
    if re.search(r"NOT\s+NULL", relaxed, flags=re.IGNORECASE) and "DEFAULT" not in relaxed.upper():
        relaxed = re.sub(r"\s+NOT\s+NULL", "", relaxed, flags=re.IGNORECASE)
    return relaxed

def init_db() -> None:
    with db_conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS items ("
            + ", ".join(f"{name} {definition}" for name, definition in ITEM_COLUMNS.items())
            + ")"
        )
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(items)").fetchall()}
        for name, definition in ITEM_COLUMNS.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE items ADD COLUMN {name} {_addable_definition(definition)}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_items_status ON items(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_items_normalized_url ON items(normalized_url)")
