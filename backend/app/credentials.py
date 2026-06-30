from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from dotenv import dotenv_values

from app.adapters.base import AdapterError

DEFAULT_COOKIE_SECRET_DIR = Path.home() / ".config" / "wechat-LLM-wiki" / "secrets"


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
        source: str | None = None,
        file_path: Path | None = None,
    ) -> None:
        details = {
            "platform": platform,
            "credential_type": "cookie",
            "credential_status": status,
            "credential_env_vars": cookie_env_vars(platform),
            "credential": _credential_metadata(credential),
        }
        if source:
            details["credential_source"] = source
        if file_path:
            details["credential_file"] = file_path.as_posix()

        super().__init__(
            message,
            retryable=True,
            error_type=_credential_error_type(status),
            details=details,
        )
        self.platform = platform
        self.status = status
        self.credential = credential


class CookieCredentialProvider:
    """Loads user-provided platform cookies without exposing secret values downstream."""

    def __init__(
        self,
        environ: Mapping[str, str | None] | None = None,
        *,
        env_file: str | Path | None = None,
        default_secret_dir: str | Path | None = None,
    ) -> None:
        self.environ = environ if environ is not None else os.environ
        self.env_file_values = _load_env_file(env_file if env_file is not None else ".env") if environ is None or env_file is not None else {}
        self.default_secret_dir = Path(default_secret_dir).expanduser() if default_secret_dir else DEFAULT_COOKIE_SECRET_DIR

    def get_cookie(self, platform: str) -> CookieCredential | None:
        key_prefix = _platform_key(platform)
        direct_key = f"{key_prefix}_COOKIE"
        file_key = f"{key_prefix}_COOKIE_FILE"

        cookie = self._config_value(direct_key)
        if cookie:
            return CookieCredential(platform=platform, cookie=cookie, source=direct_key)

        cookie_file = self._config_value(file_key)
        if cookie_file:
            return self._read_cookie_file(platform, Path(cookie_file).expanduser(), file_key, required=True)

        default_path = self.default_secret_dir / f"{_platform_key(platform).lower()}.cookie"
        return self._read_cookie_file(platform, default_path, "DEFAULT_COOKIE_FILE", required=False)

    def _config_value(self, key: str) -> str:
        for source in (self.environ, self.env_file_values):
            value = str(source.get(key) or "").strip()
            if value:
                return value
        return ""

    def _read_cookie_file(self, platform: str, path: Path, source: str, *, required: bool) -> CookieCredential | None:
        if not path.exists():
            if required:
                raise CredentialError(
                    platform=platform,
                    status="file_not_found",
                    source=source,
                    file_path=path,
                    message=f"Configured {source} does not exist; update the cookie file path and retry.",
                )
            return None
        try:
            cookie = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise CredentialError(
                platform=platform,
                status="file_unreadable",
                source=source,
                file_path=path,
                message=f"Configured {source} cannot be read: {exc}",
            ) from exc
        if not cookie:
            raise CredentialError(
                platform=platform,
                status="empty",
                source=source,
                file_path=path,
                message=f"Configured {source} is empty; update the cookie file and retry.",
            )
        return CookieCredential(platform=platform, cookie=cookie, source=source)


def _platform_key(platform: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in platform.upper()).strip("_")


def cookie_env_vars(platform: str) -> list[str]:
    key_prefix = _platform_key(platform)
    return [f"{key_prefix}_COOKIE", f"{key_prefix}_COOKIE_FILE"]


def _load_env_file(env_file: str | Path | None) -> Mapping[str, str | None]:
    if not env_file:
        return {}
    path = Path(env_file)
    if not path.exists():
        return {}
    return dotenv_values(path)


def _credential_error_type(status: str) -> str:
    return {
        "refresh_required": "credential_refresh_required",
        "required": "credential_required",
        "file_not_found": "credential_file_not_found",
        "file_unreadable": "credential_file_unreadable",
        "empty": "credential_empty",
    }.get(status, "credential_required")


def _credential_metadata(credential: CookieCredential | None) -> dict:
    if not credential:
        return {"present": False}
    return {
        "present": True,
        "source": credential.source,
        "fingerprint": credential.fingerprint,
    }
