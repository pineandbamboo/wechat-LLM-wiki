import json
import uuid
from datetime import datetime, timezone
from app.db import ITEM_COLUMNS, db_conn
from app.models.item import Item, ItemStatus

# Fields callers may pass to ``update``: real columns plus JSON/bool virtual
# fields that are converted before hitting SQL.
_UPDATABLE_FIELDS = set(ITEM_COLUMNS) | {"error_details", "sync_detail"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_item(row) -> Item:
    data = dict(row)
    data["tags"] = json.loads(data.pop("tags_json") or "[]")
    sync_detail_json = data.pop("sync_detail_json", None)
    data["sync_detail"] = json.loads(sync_detail_json) if sync_detail_json else None
    error_details_json = data.pop("error_details_json", None)
    data["error_details"] = json.loads(error_details_json) if error_details_json else None
    if data.get("error_retryable") is not None:
        data["error_retryable"] = bool(data["error_retryable"])
    return Item(**data)


class ItemRepository:
    def create(
        self,
        original_url: str | None,
        text: str | None,
        note: str | None,
        tags: list[str],
        source_hint: str | None = None,
        payload_path: str | None = None,
    ) -> Item:
        item_id = str(uuid.uuid4())
        now = _now()
        with db_conn() as conn:
            conn.execute(
                """
                INSERT INTO items(
                    id, original_url, normalized_url, status, note, text, payload_path, source_hint,
                    tags_json, sync_status, weknora_sync_status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    original_url,
                    original_url,
                    ItemStatus.received.value,
                    note,
                    text,
                    payload_path,
                    source_hint,
                    json.dumps(tags, ensure_ascii=False),
                    "pending",
                    "pending",
                    now,
                    now,
                ),
            )
        return self.get(item_id)

    def get(self, item_id: str) -> Item:
        with db_conn() as conn:
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise KeyError(item_id)
        return _row_to_item(row)

    def update(self, item_id: str, **fields) -> Item:
        if not fields:
            return self.get(item_id)
        unknown = set(fields) - _UPDATABLE_FIELDS
        if unknown:
            raise ValueError(f"Unknown item fields: {sorted(unknown)}")
        if "error_details" in fields:
            details = fields.pop("error_details")
            fields["error_details_json"] = json.dumps(details, ensure_ascii=False) if details else None
        if "sync_detail" in fields:
            detail = fields.pop("sync_detail")
            fields["sync_detail_json"] = json.dumps(detail, ensure_ascii=False) if detail else None
        if "error_retryable" in fields and fields["error_retryable"] is not None:
            fields["error_retryable"] = 1 if fields["error_retryable"] else 0
        fields["updated_at"] = _now()
        assignments = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [item_id]
        with db_conn() as conn:
            conn.execute(f"UPDATE items SET {assignments} WHERE id = ?", values)
        return self.get(item_id)

    def delete(self, item_id: str) -> None:
        """Remove the ingest index record only; raw packages and wiki pages
        are never touched here (raw immutability per AGENTS.md)."""
        with db_conn() as conn:
            cursor = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cursor.rowcount == 0:
            raise KeyError(item_id)

    def list(self, status: str | None = None, limit: int = 50) -> list[Item]:
        with db_conn() as conn:
            if status:
                rows = conn.execute("SELECT * FROM items WHERE status = ? ORDER BY created_at DESC LIMIT ?", (status, limit)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM items ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [_row_to_item(row) for row in rows]
