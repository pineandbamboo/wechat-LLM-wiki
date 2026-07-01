import json
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

from app.adapters.base import AdapterError
from app.core.config import settings


class HttpFileDownloader:
    async def download(self, url: str, raw_dir: Path) -> Path:
        headers = {
            "User-Agent": "wechat-to-llm-wiki/0.2 (+personal archival; single user-submitted file URL)",
            "Accept": "*/*",
        }
        try:
            async with httpx.AsyncClient(
                timeout=settings.request_timeout_seconds,
                follow_redirects=True,
                headers=headers,
            ) as client:
                response = await client.get(url)
        except httpx.TimeoutException as exc:
            raise AdapterError(
                f"File URL download timed out after {settings.request_timeout_seconds} seconds.",
                retryable=True,
                error_type="file_download_timeout",
            ) from exc
        except httpx.RequestError as exc:
            raise AdapterError(
                f"Failed to download file URL: {exc}",
                retryable=True,
                error_type="file_download_failed",
            ) from exc

        if response.status_code >= 400:
            raise AdapterError(
                f"File URL returned HTTP {response.status_code}.",
                retryable=response.status_code >= 500,
                error_type="file_download_bad_status",
            )
        if not response.content:
            raise AdapterError(
                "Downloaded file URL returned an empty body.",
                retryable=False,
                error_type="file_download_empty_body",
            )
        if len(response.content) > settings.document_max_file_size_bytes:
            raise AdapterError(
                (
                    f"Downloaded file size {len(response.content)} bytes exceeds configured maximum "
                    f"{settings.document_max_file_size_bytes} bytes."
                ),
                retryable=False,
                error_type="document_file_too_large",
            )

        target = raw_dir / "archive" / _filename_from_url(url)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        (raw_dir / "response_headers.json").write_text(
            json.dumps(dict(response.headers), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return target


def _filename_from_url(url: str) -> str:
    name = Path(unquote(urlparse(url).path)).name
    if name:
        return name
    return "downloaded-file"
