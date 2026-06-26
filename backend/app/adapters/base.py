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
    platform: str = "unknown"

    def can_handle(self, url: str) -> bool:
        raise NotImplementedError

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        raise NotImplementedError
