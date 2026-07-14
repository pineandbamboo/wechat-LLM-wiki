import json
import logging
import shutil
from pathlib import Path
from app.adapters.base import AdapterError
from app.adapters.factory import AdapterFactory
from app.core.config import settings
from app.digest.service import DigestService
from app.ingest.classifier import PlatformClassifier
from app.ingest.file_classifier import FileClassification, FileClassifier
from app.ingest.file_downloader import HttpFileDownloader
from app.ingest.input_router import InputKind, InputRouter
from app.ingest.raw_package import RawPackageManager
from app.models.item import ItemStatus, Platform
from app.repositories.items import ItemRepository
from app.sync.base import WikiDocument
from app.sync.dispatcher import SyncDispatcher
from app.sync.registry import build_sync_dispatcher
from app.wiki.compiler import WikiCompiler
from app.wiki.lint import maybe_autolint
from app.wiki.questions import QuestionMatcher

logger = logging.getLogger(__name__)


class IngestProcessor:
    def __init__(
        self,
        repo: ItemRepository,
        classifier: PlatformClassifier | None = None,
        raw_manager: RawPackageManager | None = None,
        adapters: AdapterFactory | None = None,
        compiler: WikiCompiler | None = None,
        sync: SyncDispatcher | None = None,
        input_router: InputRouter | None = None,
        file_classifier: FileClassifier | None = None,
        file_downloader: HttpFileDownloader | None = None,
        digest: DigestService | None = None,
        question_matcher: QuestionMatcher | None = None,
    ) -> None:
        self.repo = repo
        self.classifier = classifier or PlatformClassifier()
        self.raw_manager = raw_manager or RawPackageManager()
        self.adapters = adapters or AdapterFactory()
        self.compiler = compiler or WikiCompiler()
        self.sync = sync or build_sync_dispatcher(root=self.compiler.root)
        self.input_router = input_router or InputRouter()
        self.file_classifier = file_classifier or FileClassifier()
        self.file_downloader = file_downloader or HttpFileDownloader()
        self.digest = digest or DigestService()
        self.question_matcher = question_matcher or QuestionMatcher(root=self.compiler.root)

    async def process(self, item_id: str):
        item = self.repo.get(item_id)
        pkg = None
        source_path = None
        try:
            route = self.input_router.route(item)
            platform = self._classify_route(item, route.kind)
            item = self.repo.update(item.id, platform=platform.value, status=ItemStatus.identified.value)
            pkg = self.raw_manager.create(item, platform)
            item = self.repo.update(item.id, raw_path=pkg.path.as_posix(), status=ItemStatus.archived.value)
            adapter = self.adapters.get(platform)

            if route.kind == InputKind.text:
                text = route.text or ""
                pkg.write_text("original.txt", text)
                pkg.update_metadata(text_input_stored=True)
                parsed = await adapter.convert_text(text, pkg.path, note=item.note)
            elif route.kind == InputKind.file:
                file_path, classification = self._archive_local_file(item.payload_path, pkg.path)
                self._record_file_metadata(pkg.path, file_path, classification, source_kind="local_file")
                parsed = await adapter.convert_local(file_path, pkg.path)
            elif route.kind == InputKind.url and platform in {Platform.pdf, Platform.document}:
                url = self._require_url(route)
                file_path = await self.file_downloader.download(url, pkg.path)
                classification = self.file_classifier.classify_path(file_path)
                self._record_file_metadata(pkg.path, file_path, classification, source_kind="url_download")
                parsed = await adapter.convert_local(file_path, pkg.path, source_url=url)
            elif platform == Platform.wechat_article and item.payload_path:
                parsed = await adapter.fetch_from_html_path(
                    self._require_url(route), Path(item.payload_path), pkg.path
                )
            else:
                parsed = await adapter.fetch(self._require_url(route), pkg.path)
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
                    sync_status="skipped",
                    sync_detail={"overall": "skipped", "targets": [], "results": []},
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
            digest_result = await self.digest.digest_source_page(source_path)
            self.compiler.append_log(
                "digest",
                item.id,
                digest_result.status,
                f"source={source_path.as_posix()} model={digest_result.model or 'null'} warnings={len(digest_result.warnings)}",
            )
            question_result = self.question_matcher.check_source(source_path, write=True)
            item = self.repo.update(item.id, status=ItemStatus.questions_checked.value)
            self.compiler.append_log(
                "questions",
                item.id,
                "completed",
                (
                    f"source={source_path.as_posix()} matches={len(question_result.matches)} "
                    f"open_questions={len(question_result.open_questions)}"
                ),
            )
            doc = WikiDocument.from_source_page(source_path)
            outcome = await self.sync.publish(doc)
            sync_error = outcome.error_summary() if outcome.overall in {"failed", "partial"} else None
            weknora_result = outcome.result_for("weknora")
            legacy_weknora_status = weknora_result.status if weknora_result else "skipped"
            self.compiler.update_sync_status(
                source_path,
                outcome.overall,
                outcome.target_names,
                legacy_weknora_status=legacy_weknora_status,
                legacy_weknora_knowledge_id=None,
                error=sync_error,
            )
            final_status = (
                ItemStatus.synced.value
                if outcome.overall in {"success", "skipped", "unchanged", "partial"}
                else ItemStatus.failed.value
            )
            item = self.repo.update(
                item.id,
                sync_status=outcome.overall,
                sync_detail=outcome.to_dict(),
                weknora_sync_status=legacy_weknora_status,
                weknora_knowledge_id=None,
                status=final_status,
                error_message=sync_error,
            )
            targets = ",".join(outcome.target_names) or "none"
            self.compiler.append_log(
                "ingest",
                item.id,
                item.status,
                f"source={source_path.as_posix()} sync={outcome.overall} targets={targets} weknora={legacy_weknora_status}",
            )
            # P-D3.5: drift is the dominant failure mode — lint on a timer,
            # not on memory. Never raises; a lint failure cannot sink ingest.
            maybe_autolint(self.compiler.root)
            return item
        except Exception as exc:
            is_adapter_error = isinstance(exc, AdapterError)
            retryable = is_adapter_error and exc.retryable
            error_type = getattr(exc, "error_type", exc.__class__.__name__)
            error_details = getattr(exc, "details", None) or None
            logger.exception("ingest failed for item %s", item.id)
            if pkg:
                try:
                    self.raw_manager.save_failure(pkg, "process", exc, retryable=retryable)
                except Exception:
                    logger.exception("could not write failure.json for item %s", item.id)
            if source_path:
                try:
                    self.compiler.update_sync_status(
                        source_path,
                        "failed",
                        targets=[],
                        legacy_weknora_status="failed",
                        error=str(exc),
                    )
                except Exception:
                    logger.exception("could not mark sync failure on %s", source_path)
            self.compiler.append_log("ingest", item.id, ItemStatus.failed.value, str(exc))
            return self.repo.update(
                item.id,
                status=ItemStatus.failed.value,
                sync_status="failed" if source_path else item.sync_status,
                weknora_sync_status="failed" if source_path else item.weknora_sync_status,
                error_message=str(exc),
                error_type=error_type,
                error_retryable=retryable,
                error_details=error_details,
            )

    @staticmethod
    def _require_url(route) -> str:
        if not route.url:
            raise AdapterError(
                "A URL is required for this ingest route but none was provided.",
                retryable=False,
                error_type="missing_url",
            )
        return route.url

    def _classify_route(self, item, kind: InputKind) -> Platform:
        if kind == InputKind.file:
            return self.file_classifier.classify_path(Path(item.payload_path)).platform  # type: ignore[arg-type]
        if kind == InputKind.url:
            return self.classifier.classify(item.original_url, item.source_hint)
        return self.classifier.classify(None, item.source_hint)

    def _archive_local_file(self, payload_path: str | None, raw_dir: Path) -> tuple[Path, FileClassification]:
        if not payload_path:
            raise AdapterError(
                "payload_path is required for local file ingest.",
                retryable=False,
                error_type="missing_payload_path",
            )
        source = Path(payload_path).expanduser()
        if not source.exists() or not source.is_file():
            raise AdapterError(
                f"Local file does not exist: {source}",
                retryable=False,
                error_type="local_file_missing",
            )
        source_size = source.stat().st_size
        if source_size > settings.document_max_file_size_bytes:
            raise AdapterError(
                (
                    f"Local file size {source_size} bytes exceeds configured maximum "
                    f"{settings.document_max_file_size_bytes} bytes."
                ),
                retryable=False,
                error_type="document_file_too_large",
            )
        classification = self.file_classifier.classify_path(source)
        target = raw_dir / "archive" / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        return target, classification

    def _record_file_metadata(
        self,
        raw_dir: Path,
        file_path: Path,
        classification: FileClassification,
        *,
        source_kind: str,
    ) -> None:
        pkg_metadata = raw_dir / "metadata.json"
        if not pkg_metadata.exists():
            return
        data = json.loads(pkg_metadata.read_text(encoding="utf-8"))
        data.update(
            {
                "source_kind": source_kind,
                "original_file_name": file_path.name,
                "stored_file_path": file_path.as_posix(),
                "media_type": classification.media_type.value,
                "mime_type": classification.mime_type,
                "file_size_bytes": file_path.stat().st_size,
            }
        )
        pkg_metadata.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
