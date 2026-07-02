from pathlib import Path

import pytest

from app.credentials import (
    ApiKeyCredential,
    ApiKeyCredentialError,
    ApiKeyCredentialProvider,
    CookieCredential,
    CookieCredentialProvider,
    CredentialError,
    api_key_env_vars,
    cookie_env_vars,
)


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


def test_api_key_credential_provider_reads_direct_env_without_leaking_secret():
    provider = ApiKeyCredentialProvider({"DEEPSEEK_API_KEY": "sk-secret"})

    credential = provider.get_api_key("deepseek")

    assert credential is not None
    assert credential.provider == "deepseek"
    assert credential.api_key == "sk-secret"
    assert credential.source == "DEEPSEEK_API_KEY"
    assert len(credential.fingerprint) == 12
    assert credential.fingerprint != credential.api_key


def test_api_key_credential_provider_reads_configured_file(tmp_path: Path):
    key_file = tmp_path / "deepseek.api_key"
    key_file.write_text("sk-from-file\n", encoding="utf-8")
    key_file.chmod(0o600)
    provider = ApiKeyCredentialProvider({"DEEPSEEK_API_KEY_FILE": key_file.as_posix()})

    credential = provider.get_api_key("deepseek")

    assert credential is not None
    assert credential.api_key == "sk-from-file"
    assert credential.source == "DEEPSEEK_API_KEY_FILE"


def test_api_key_credential_provider_reads_dotenv_file(tmp_path: Path):
    key_file = tmp_path / "deepseek.api_key"
    key_file.write_text("sk-from-dotenv\n", encoding="utf-8")
    key_file.chmod(0o600)
    env_file = tmp_path / ".env"
    env_file.write_text(f"DEEPSEEK_API_KEY_FILE={key_file.as_posix()}\n", encoding="utf-8")
    provider = ApiKeyCredentialProvider({}, env_file=env_file)

    credential = provider.get_api_key("deepseek")

    assert credential is not None
    assert credential.api_key == "sk-from-dotenv"
    assert credential.source == "DEEPSEEK_API_KEY_FILE"


def test_api_key_credential_provider_reads_default_secret_file(tmp_path: Path):
    key_file = tmp_path / "deepseek.api_key"
    key_file.write_text("sk-default\n", encoding="utf-8")
    key_file.chmod(0o600)
    provider = ApiKeyCredentialProvider({}, default_secret_dir=tmp_path)

    credential = provider.get_api_key("deepseek")

    assert credential is not None
    assert credential.api_key == "sk-default"
    assert credential.source == "DEFAULT_API_KEY_FILE"


def test_api_key_credential_provider_raises_for_configured_missing_file(tmp_path: Path):
    missing = tmp_path / "missing.api_key"
    provider = ApiKeyCredentialProvider({"DEEPSEEK_API_KEY_FILE": missing.as_posix()})

    with pytest.raises(ApiKeyCredentialError) as exc:
        provider.get_api_key("deepseek")

    assert exc.value.error_type == "credential_file_not_found"
    assert exc.value.retryable is True
    assert exc.value.details["credential_type"] == "api_key"
    assert exc.value.details["credential_status"] == "file_not_found"
    assert exc.value.details["credential_source"] == "DEEPSEEK_API_KEY_FILE"
    assert exc.value.details["credential_file"] == missing.as_posix()
    assert "api_key" not in exc.value.details["credential"]


def test_api_key_credential_provider_raises_for_empty_file(tmp_path: Path):
    key_file = tmp_path / "empty.api_key"
    key_file.write_text("\n", encoding="utf-8")
    key_file.chmod(0o600)
    provider = ApiKeyCredentialProvider({"DEEPSEEK_API_KEY_FILE": key_file.as_posix()})

    with pytest.raises(ApiKeyCredentialError) as exc:
        provider.get_api_key("deepseek")

    assert exc.value.error_type == "credential_empty"
    assert exc.value.details["credential_status"] == "empty"


def test_api_key_credential_provider_rejects_group_or_world_readable_file(tmp_path: Path):
    key_file = tmp_path / "open.api_key"
    key_file.write_text("sk-too-open\n", encoding="utf-8")
    key_file.chmod(0o644)
    provider = ApiKeyCredentialProvider({"DEEPSEEK_API_KEY_FILE": key_file.as_posix()})

    with pytest.raises(ApiKeyCredentialError) as exc:
        provider.get_api_key("deepseek")

    assert exc.value.error_type == "credential_permission_too_open"
    assert exc.value.details["credential_status"] == "permission_too_open"
    assert exc.value.details["credential_file_mode"] == "0o644"


def test_api_key_env_vars_normalize_provider_names():
    assert api_key_env_vars("deepseek") == ["DEEPSEEK_API_KEY", "DEEPSEEK_API_KEY_FILE"]
    assert api_key_env_vars("openai-compatible") == ["OPENAI_COMPATIBLE_API_KEY", "OPENAI_COMPATIBLE_API_KEY_FILE"]


def test_api_key_credential_error_details_are_machine_readable_without_raw_key():
    credential = ApiKeyCredential(provider="deepseek", api_key="sk-secret", source="DEEPSEEK_API_KEY")

    error = ApiKeyCredentialError(
        provider="deepseek",
        status="refresh_required",
        credential=credential,
        message="API key expired",
    )

    assert error.error_type == "credential_refresh_required"
    assert error.retryable is True
    assert error.details["credential_env_vars"] == ["DEEPSEEK_API_KEY", "DEEPSEEK_API_KEY_FILE"]
    assert error.details["credential"]["present"] is True
    assert error.details["credential"]["source"] == "DEEPSEEK_API_KEY"
    assert "fingerprint" in error.details["credential"]
    assert "api_key" not in error.details["credential"]
