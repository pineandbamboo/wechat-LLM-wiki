import contextlib
import io
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path

from app.adapters.base import AdapterError


@dataclass(frozen=True)
class ConvertedDocument:
    markdown: str
    text: str
    metadata: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


class MarkItDownConverter:
    name = "markitdown"

    @property
    def version(self) -> str | None:
        try:
            return metadata.version("markitdown")
        except metadata.PackageNotFoundError:
            return None

    def convert(self, path: Path) -> ConvertedDocument:
        try:
            from markitdown import MarkItDown
        except ImportError as exc:
            raise AdapterError(
                "MarkItDown is not installed. Install the markitdown package to enable document ingest.",
                retryable=False,
                error_type="markitdown_missing",
            ) from exc

        stderr = io.StringIO()
        try:
            with contextlib.redirect_stderr(stderr):
                result = MarkItDown().convert(str(path))
        except Exception as exc:
            raise AdapterError(
                f"MarkItDown failed to convert document: {exc}",
                retryable=False,
                error_type="document_conversion_failed",
            ) from exc

        markdown = getattr(result, "text_content", None) or getattr(result, "markdown", None) or ""
        text = getattr(result, "text_content", None) or markdown
        title = getattr(result, "title", None)
        meta = {"title": title} if title else {}
        return ConvertedDocument(markdown=markdown, text=text, metadata=meta, warnings=_stderr_warnings(stderr.getvalue()))


def _stderr_warnings(stderr_text: str, limit: int = 5) -> list[str]:
    warnings: list[str] = []
    seen: set[str] = set()
    for line in stderr_text.splitlines():
        message = line.strip()
        if not message or message in seen:
            continue
        seen.add(message)
        warnings.append(f"converter stderr: {message}")
        if len(warnings) >= limit:
            remaining = len({ln.strip() for ln in stderr_text.splitlines() if ln.strip()}) - limit
            if remaining > 0:
                warnings.append(f"converter stderr: {remaining} additional unique warning(s) suppressed")
            break
    return warnings
