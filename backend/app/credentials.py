from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from app.adapters.base import AdapterError


@dataclass(frozen=True)
class CookieCredential:
    platform: str
    cookie: str
    source: str

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.cookie.encode("utf-8")).hexdigest()[:12]


class CredentialError(AdapterError):
    def __init__(
        self,
        *,
        platform: str,
        status: str,
        message: str,
        credential: CookieCredential | None = None,
    ) -> None:
        super().__init__(
            message,
            retryable=True,
            error_type="credential_refresh_required" if status == "refresh_required" else "credential_required",
            details={
                "platform": platform,
                "credential_type": "cookie",
                "credential_status": status,
                "credential_env_vars": cookie_env_vars(platform),
                "credential": _credential_metadata(credential),
            },
        )
        self.platform = platform
        self.status = status
        self.credential = credential


class CookieCredentialProvider:
    """Loads user-provided platform cookies without exposing secret values downstream."""

    def __init__(self, environ: dict[str, str] | None = None) -> None:
        self.environ = environ if environ is not None else os.environ

    def get_cookie(self, platform: str) -> CookieCredential | None:
        key_prefix = _platform_key(platform)
        direct_key = f"{key_prefix}_COOKIE"
        file_key = f"{key_prefix}_COOKIE_FILE"

        cookie = str(self.environ.get(direct_key) or "").strip()
        if cookie:
            return CookieCredential(platform=platform, cookie=cookie, source=direct_key)

        cookie_file = str(self.environ.get(file_key) or "").strip()
        if not cookie_file:
            return None

        path = Path(cookie_file).expanduser()
        if not path.exists():
            return None
        cookie = path.read_text(encoding="utf-8").strip()
        if not cookie:
            return None
        return CookieCredential(platform=platform, cookie=cookie, source=file_key)


def _platform_key(platform: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in platform.upper()).strip("_")


def cookie_env_vars(platform: str) -> list[str]:
    key_prefix = _platform_key(platform)
    return [f"{key_prefix}_COOKIE", f"{key_prefix}_COOKIE_FILE"]


def _credential_metadata(credential: CookieCredential | None) -> dict:
    if not credential:
        return {"present": False}
    return {
        "present": True,
        "source": credential.source,
        "fingerprint": credential.fingerprint,
    }
