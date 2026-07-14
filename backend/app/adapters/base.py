from pathlib import Path

from app.models.parsed import ParsedItem


class AdapterError(Exception):
    def __init__(
        self,
        message: str,
        *,
        retryable: bool = False,
        error_type: str = "adapter_error",
        details: dict | None = None,
    ):
        super().__init__(message)
        self.retryable = retryable
        self.error_type = error_type
        self.details = details or {}


class BaseAdapter:
    """Common adapter interface.

    Subclasses implement the operations they support; unsupported operations
    raise a structured ``AdapterError`` so the ingest state machine records a
    clear, non-retryable failure instead of crashing on ``AttributeError``.
    """

    platform: str = "unknown"

    def can_handle(self, url: str) -> bool:
        raise NotImplementedError

    def _unsupported(self, operation: str) -> AdapterError:
        return AdapterError(
            f"Adapter for platform '{self.platform}' does not support {operation}.",
            retryable=False,
            error_type="unsupported_operation",
            details={"platform": self.platform, "operation": operation},
        )

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        raise self._unsupported("fetching a URL")

    async def convert_text(self, text: str, raw_dir: Path, *, note: str | None = None) -> ParsedItem:
        raise self._unsupported("converting raw text")

    async def convert_local(
        self, file_path: Path, raw_dir: Path, source_url: str | None = None
    ) -> ParsedItem:
        raise self._unsupported("converting a local file")

    async def fetch_from_html_path(self, url: str, html_path: Path, raw_dir: Path) -> ParsedItem:
        raise self._unsupported("parsing a saved HTML payload")
