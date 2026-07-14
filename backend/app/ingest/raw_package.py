import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from app.core.config import settings
from app.models.item import Item, Platform
from app.models.parsed import ParsedItem
from app.utils.hash import sha256_dir
from app.utils.slug import make_slug

logger = logging.getLogger(__name__)


class RawPackage:
    def __init__(self, path: Path):
        self.path = path

    @property
    def metadata_path(self) -> Path:
        return self.path / "metadata.json"

    def write_json(self, name: str, data: dict) -> None:
        p = self.path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            raise FileExistsError(f"Raw file already exists: {p}")
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def update_metadata(self, **fields) -> None:
        data = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        data.update(fields)
        self.metadata_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def write_text(self, name: str, content: str) -> None:
        p = self.path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            raise FileExistsError(f"Raw file already exists: {p}")
        p.write_text(content, encoding="utf-8")

    def hash(self) -> str:
        return sha256_dir(self.path, exclude={"metadata.json"})

class RawPackageManager:
    def create(self, item: Item, platform: Platform) -> RawPackage:
        now = datetime.now(timezone.utc)
        short = item.id.split("-")[0]
        slug = make_slug(item.original_url or item.payload_path or item.text or item.note or "note", fallback="item", max_length=36)
        dirname = f"{now.strftime('%Y%m%d-%H%M%S')}-{platform.value}-{slug}-{short}"
        path = settings.knowledge_base_root / "raw" / platform.value / dirname
        path.mkdir(parents=True, exist_ok=False)
        (path / "assets").mkdir(exist_ok=True)
        (path / "archive").mkdir(exist_ok=True)
        pkg = RawPackage(path)
        pkg.write_json("metadata.json", {
            "item_id": item.id,
            "original_url": item.original_url,
            "source_url": item.original_url,
            "normalized_url": item.normalized_url,
            "platform": platform.value,
            "source_hint": item.source_hint,
            "payload_path": item.payload_path,
            "note": item.note,
            "text_input_stored": False,
            "tags": item.tags,
            "status": "archived",
            "raw_sha256": None,
            "collected_at": now.isoformat(),
            "created_at": now.isoformat(),
        })
        pkg.write_text("raw_url.txt", (item.original_url or item.payload_path or "").strip() + "\n")
        return pkg

    def save_parsed(self, pkg: RawPackage, parsed: ParsedItem) -> None:
        pkg.write_json("parsed.json", parsed.model_dump(mode="json"))
        pkg.update_metadata(
            source_url=parsed.source_url,
            canonical_source=parsed.canonical_source,
            content_hash=parsed.raw_metadata.get("content_hash"),
            parsing_status="partial" if parsed.warnings else "success",
            warnings=parsed.warnings,
        )
        markdown = parsed.markdown or f"# {parsed.title}\n\n## Content\n\n{parsed.text or ''}\n"
        pkg.write_text("content.md", markdown)
        if parsed.transcript:
            pkg.write_text("transcript.md", parsed.transcript)

    def finalize(self, pkg: RawPackage, raw_sha256: str, status: str = "normalized") -> None:
        pkg.update_metadata(
            raw_sha256=raw_sha256,
            status=status,
            finalized_at=datetime.now(timezone.utc).isoformat(),
        )

    def save_failure(self, pkg: RawPackage, stage: str, exc: Exception, retryable: bool = False) -> None:
        p = pkg.path / "failure.json"
        if p.exists():
            p = pkg.path / f"failure-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.json"
        details = getattr(exc, "details", None) or {}
        data = {
            "stage": stage,
            "error_type": getattr(exc, "error_type", exc.__class__.__name__),
            "message": str(exc),
            "retryable": retryable,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if details:
            data["details"] = details
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            pkg.update_metadata(
                status="failed",
                error_type=data["error_type"],
                error_message=str(exc),
                retryable=retryable,
                error_details=details or None,
            )
        except Exception:
            # failure.json was already written above; a broken metadata.json
            # must not mask the original ingest error.
            logger.exception("could not record failure in metadata.json under %s", pkg.path)
