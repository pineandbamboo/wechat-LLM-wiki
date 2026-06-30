from pathlib import Path

import pytest

from app.credentials import CookieCredential, CookieCredentialProvider, CredentialError, cookie_env_vars


def test_cookie_credential_provider_reads_direct_env_without_leaking_secret():
    provider = CookieCredentialProvider({"BILIBILI_COOKIE": "SESSDATA=abc; bili_jct=def"})

    credential = provider.get_cookie("bilibili")

    assert credential is not None
    assert credential.platform == "bilibili"
    assert credential.cookie == "SESSDATA=abc; bili_jct=def"
    assert credential.source == "BILIBILI_COOKIE"
    assert len(credential.fingerprint) == 12
    assert credential.fingerprint != credential.cookie


def test_cookie_credential_provider_reads_cookie_file(tmp_path: Path):
    cookie_file = tmp_path / "bilibili.cookie"
    cookie_file.write_text("SESSDATA=file-session\n", encoding="utf-8")
    provider = CookieCredentialProvider({"BILIBILI_COOKIE_FILE": cookie_file.as_posix()})

    credential = provider.get_cookie("bilibili")

    assert credential is not None
    assert credential.cookie == "SESSDATA=file-session"
    assert credential.source == "BILIBILI_COOKIE_FILE"


def test_cookie_credential_provider_reads_dotenv_file(tmp_path: Path):
    cookie_file = tmp_path / "bilibili.cookie"
    cookie_file.write_text("SESSDATA=dotenv-session\n", encoding="utf-8")
    env_file = tmp_path / ".env"
    env_file.write_text(f"BILIBILI_COOKIE_FILE={cookie_file.as_posix()}\n", encoding="utf-8")
    provider = CookieCredentialProvider({}, env_file=env_file)

    credential = provider.get_cookie("bilibili")

    assert credential is not None
    assert credential.cookie == "SESSDATA=dotenv-session"
    assert credential.source == "BILIBILI_COOKIE_FILE"


def test_cookie_credential_provider_reads_default_secret_file(tmp_path: Path):
    cookie_file = tmp_path / "bilibili.cookie"
    cookie_file.write_text("SESSDATA=default-session\n", encoding="utf-8")
    provider = CookieCredentialProvider({}, default_secret_dir=tmp_path)

    credential = provider.get_cookie("bilibili")

    assert credential is not None
    assert credential.cookie == "SESSDATA=default-session"
    assert credential.source == "DEFAULT_COOKIE_FILE"


def test_cookie_credential_provider_raises_for_configured_missing_cookie_file(tmp_path: Path):
    missing = tmp_path / "missing.cookie"
    provider = CookieCredentialProvider({"BILIBILI_COOKIE_FILE": missing.as_posix()})

    with pytest.raises(CredentialError) as exc:
        provider.get_cookie("bilibili")

    assert exc.value.error_type == "credential_file_not_found"
    assert exc.value.retryable is True
    assert exc.value.details["credential_status"] == "file_not_found"
    assert exc.value.details["credential_source"] == "BILIBILI_COOKIE_FILE"
    assert exc.value.details["credential_file"] == missing.as_posix()
    assert "cookie" not in exc.value.details["credential"]


def test_cookie_credential_provider_raises_for_empty_cookie_file(tmp_path: Path):
    cookie_file = tmp_path / "empty.cookie"
    cookie_file.write_text("\n", encoding="utf-8")
    provider = CookieCredentialProvider({"BILIBILI_COOKIE_FILE": cookie_file.as_posix()})

    with pytest.raises(CredentialError) as exc:
        provider.get_cookie("bilibili")

    assert exc.value.error_type == "credential_empty"
    assert exc.value.retryable is True
    assert exc.value.details["credential_status"] == "empty"
    assert exc.value.details["credential_source"] == "BILIBILI_COOKIE_FILE"
    assert exc.value.details["credential_file"] == cookie_file.as_posix()


def test_cookie_credential_provider_normalizes_platform_env_names():
    assert cookie_env_vars("xiaohongshu") == ["XIAOHONGSHU_COOKIE", "XIAOHONGSHU_COOKIE_FILE"]
    assert cookie_env_vars("wechat-article") == ["WECHAT_ARTICLE_COOKIE", "WECHAT_ARTICLE_COOKIE_FILE"]


def test_credential_error_details_are_machine_readable_without_raw_cookie():
    credential = CookieCredential(platform="bilibili", cookie="SESSDATA=secret", source="BILIBILI_COOKIE")

    error = CredentialError(
        platform="bilibili",
        status="refresh_required",
        credential=credential,
        message="Cookie expired",
    )

    assert error.error_type == "credential_refresh_required"
    assert error.retryable is True
    assert error.details["credential_env_vars"] == ["BILIBILI_COOKIE", "BILIBILI_COOKIE_FILE"]
    assert error.details["credential"]["present"] is True
    assert error.details["credential"]["source"] == "BILIBILI_COOKIE"
    assert "fingerprint" in error.details["credential"]
    assert "cookie" not in error.details["credential"]
