from pathlib import Path
from app.adapters.base import AdapterError
from app.adapters.factory import AdapterFactory
from app.ingest.classifier import PlatformClassifier
from app.ingest.raw_package import RawPackageManager
from app.models.item import ItemStatus, Platform
from app.repositories.items import ItemRepository
from app.wiki.compiler import WikiCompiler
from app.wiki.weknora_sync import WeKnoraSyncService

class IngestProcessor:
    def __init__(
        self,
        repo: ItemRepository,
        classifier: PlatformClassifier | None = None,
        raw_manager: RawPackageManager | None = None,
        adapters: AdapterFactory | None = None,
        compiler: WikiCompiler | None = None,
        sync: WeKnoraSyncService | None = None,
    ) -> None:
        self.repo = repo
        self.classifier = classifier or PlatformClassifier()
        self.raw_manager = raw_manager or RawPackageManager()
        self.adapters = adapters or AdapterFactory()
        self.compiler = compiler or WikiCompiler()
        self.sync = sync or WeKnoraSyncService()

    async def process(self, item_id: str):
        item = self.repo.get(item_id)
        pkg = None
        source_path = None
        try:
            platform = self.classifier.classify(item.original_url, item.source_hint)
            item = self.repo.update(item.id, platform=platform.value, status=ItemStatus.identified.value)
            if platform in {Platform.note, Platform.personal}:
                raise NotImplementedError("Text/personal ingest is TODO")
            pkg = self.raw_manager.create(item, platform)
            item = self.repo.update(item.id, raw_path=pkg.path.as_posix(), status=ItemStatus.archived.value)
            adapter = self.adapters.get(platform)
            if platform == Platform.wechat_article and item.payload_path:
                parsed = await adapter.fetch_from_html_path(item.original_url, Path(item.payload_path), pkg.path)  # type: ignore[attr-defined,arg-type]
            else:
                parsed = await adapter.fetch(item.original_url, pkg.path)  # type: ignore[arg-type]
            item = self.repo.update(
                item.id,
                title=parsed.title,
                media_type=parsed.media_type,
                status=ItemStatus.parsed.value,
                error_message=None,
                error_type=None,
                error_retryable=None,
                error_details=None,
            )
            self.raw_manager.save_parsed(pkg, parsed)
            item = self.repo.update(item.id, status=ItemStatus.normalized.value)
            raw_hash = pkg.hash()
            self.raw_manager.finalize(pkg, raw_hash, status=ItemStatus.normalized.value)
            item = self.repo.update(item.id, raw_sha256=raw_hash)
            duplicate_source = self.compiler.find_source_by_content_hash(parsed.raw_metadata.get("content_hash"))
            if duplicate_source:
                item = self.repo.update(
                    item.id,
                    source_page_path=duplicate_source.as_posix(),
                    status=ItemStatus.duplicate.value,
                    weknora_sync_status="skipped",
                )
                self.compiler.append_log(
                    "duplicate_detected",
                    item.id,
                    item.status,
                    f"content_hash={parsed.raw_metadata.get('content_hash')} source={duplicate_source.as_posix()}",
                )
                return item
            source_path = self.compiler.compile_source(item, parsed, pkg.path, raw_hash)
            item = self.repo.update(item.id, source_page_path=source_path.as_posix(), status=ItemStatus.compiled.value)
            result = await self.sync.sync_source_page(source_path)
            sync_error = result.error if result.status == "failed" else None
            self.compiler.update_weknora_status(source_path, result.status, result.knowledge_id, sync_error)
            final_status = ItemStatus.synced.value if result.status in {"success", "skipped"} else ItemStatus.failed.value
            item = self.repo.update(
                item.id,
                weknora_sync_status=result.status,
                weknora_knowledge_id=result.knowledge_id,
                status=final_status,
                error_message=sync_error,
            )
            self.compiler.append_log("ingest", item.id, item.status, f"source={source_path.as_posix()} weknora={result.status}")
            return item
        except Exception as exc:
            is_adapter_error = isinstance(exc, AdapterError)
            retryable = is_adapter_error and exc.retryable
            error_type = getattr(exc, "error_type", exc.__class__.__name__)
            error_details = getattr(exc, "details", None) or None
            if pkg:
                try:
                    self.raw_manager.save_failure(pkg, "process", exc, retryable=retryable)
                except Exception:
                    pass
            if source_path:
                try:
                    self.compiler.update_weknora_status(source_path, "failed", error=str(exc))
                except Exception:
                    pass
            self.compiler.append_log("ingest", item.id, ItemStatus.failed.value, str(exc))
            return self.repo.update(
                item.id,
                status=ItemStatus.failed.value,
                weknora_sync_status="failed" if source_path else item.weknora_sync_status,
                error_message=str(exc),
                error_type=error_type,
                error_retryable=retryable,
                error_details=error_details,
            )
