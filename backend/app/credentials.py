from __future__ import annotations

import hashlib
import os
import stat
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


@dataclass(frozen=True)
class ApiKeyCredential:
    provider: str
    api_key: str
    source: str

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.api_key.encode("utf-8")).hexdigest()[:12]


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


class ApiKeyCredentialError(AdapterError):
    def __init__(
        self,
        *,
        provider: str,
        status: str,
        message: str,
        credential: ApiKeyCredential | None = None,
        source: str | None = None,
        file_path: Path | None = None,
        extra_details: dict | None = None,
    ) -> None:
        details = {
            "provider": provider,
            "credential_type": "api_key",
            "credential_status": status,
            "credential_env_vars": api_key_env_vars(provider),
            "credential": _api_key_credential_metadata(credential),
        }
        if source:
            details["credential_source"] = source
        if file_path:
            details["credential_file"] = file_path.as_posix()
        if extra_details:
            details.update(extra_details)

        super().__init__(
            message,
            retryable=True,
            error_type=_credential_error_type(status),
            details=details,
        )
        self.provider = provider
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


class ApiKeyCredentialProvider:
    """Loads user-provided provider API keys without exposing secret values downstream."""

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

    def get_api_key(self, provider: str) -> ApiKeyCredential | None:
        key_prefix = _platform_key(provider)
        direct_key = f"{key_prefix}_API_KEY"
        file_key = f"{key_prefix}_API_KEY_FILE"

        api_key = self._config_value(direct_key)
        if api_key:
            return ApiKeyCredential(provider=provider, api_key=api_key, source=direct_key)

        api_key_file = self._config_value(file_key)
        if api_key_file:
            return self._read_api_key_file(provider, Path(api_key_file).expanduser(), file_key, required=True)

        default_path = self.default_secret_dir / f"{_platform_key(provider).lower()}.api_key"
        return self._read_api_key_file(provider, default_path, "DEFAULT_API_KEY_FILE", required=False)

    def _config_value(self, key: str) -> str:
        for source in (self.environ, self.env_file_values):
            value = str(source.get(key) or "").strip()
            if value:
                return value
        return ""

    def _read_api_key_file(self, provider: str, path: Path, source: str, *, required: bool) -> ApiKeyCredential | None:
        if not path.exists():
            if required:
                raise ApiKeyCredentialError(
                    provider=provider,
                    status="file_not_found",
                    source=source,
                    file_path=path,
                    message=f"Configured {source} does not exist; update the API key file path and retry.",
                )
            return None
        try:
            self._validate_api_key_file_permissions(provider, path, source)
            api_key = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ApiKeyCredentialError(
                provider=provider,
                status="file_unreadable",
                source=source,
                file_path=path,
                message=f"Configured {source} cannot be read: {exc}",
            ) from exc
        if not api_key:
            raise ApiKeyCredentialError(
                provider=provider,
                status="empty",
                source=source,
                file_path=path,
                message=f"Configured {source} is empty; update the API key file and retry.",
            )
        return ApiKeyCredential(provider=provider, api_key=api_key, source=source)

    def _validate_api_key_file_permissions(self, provider: str, path: Path, source: str) -> None:
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            raise ApiKeyCredentialError(
                provider=provider,
                status="permission_too_open",
                source=source,
                file_path=path,
                message=(
                    f"Configured {source} is readable by group or others; "
                    "run chmod 600 on the API key file and retry."
                ),
                extra_details={"credential_file_mode": oct(mode)},
            )


def _platform_key(platform: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in platform.upper()).strip("_")


def cookie_env_vars(platform: str) -> list[str]:
    key_prefix = _platform_key(platform)
    return [f"{key_prefix}_COOKIE", f"{key_prefix}_COOKIE_FILE"]


def api_key_env_vars(provider: str) -> list[str]:
    key_prefix = _platform_key(provider)
    return [f"{key_prefix}_API_KEY", f"{key_prefix}_API_KEY_FILE"]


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
        "permission_too_open": "credential_permission_too_open",
    }.get(status, "credential_required")


def _credential_metadata(credential: CookieCredential | None) -> dict:
    if not credential:
        return {"present": False}
    return {
        "present": True,
        "source": credential.source,
        "fingerprint": credential.fingerprint,
    }


def _api_key_credential_metadata(credential: ApiKeyCredential | None) -> dict:
    if not credential:
        return {"present": False}
    return {
        "present": True,
        "source": credential.source,
        "fingerprint": credential.fingerprint,
    }
