from pathlib import Path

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
