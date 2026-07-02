from app.credentials import ApiKeyCredentialError, ApiKeyCredentialProvider
from app.core.config import settings
from app.digest.providers import DeepSeekDigestProvider, DigestProvider, NullDigestProvider


def build_digest_provider(api_key_provider: ApiKeyCredentialProvider | None = None) -> DigestProvider:
    provider = (settings.digest_provider or "null").strip().lower()
    if provider == "deepseek":
        resolver = api_key_provider or ApiKeyCredentialProvider()
        try:
            credential = resolver.get_api_key("deepseek")
        except ApiKeyCredentialError as exc:
            return NullDigestProvider(reason=str(exc))
        if not credential and settings.deepseek_api_key:
            credential = _settings_deepseek_credential()
        if not credential:
            return NullDigestProvider(
                reason=(
                    "DeepSeek API key is not configured; set DEEPSEEK_API_KEY, "
                    "DEEPSEEK_API_KEY_FILE, or ~/.config/wechat-LLM-wiki/secrets/deepseek.api_key"
                )
            )
        return DeepSeekDigestProvider(
            api_key=credential.api_key,
            base_url=settings.deepseek_base_url,
            model=settings.digest_model,
            timeout_seconds=settings.digest_timeout_seconds,
        )
    if provider in {"", "null", "none", "disabled"}:
        return NullDigestProvider()
    return NullDigestProvider(reason=f"unsupported digest provider: {settings.digest_provider}")


def _settings_deepseek_credential():
    from app.credentials import ApiKeyCredential

    return ApiKeyCredential(provider="deepseek", api_key=settings.deepseek_api_key or "", source="settings.deepseek_api_key")
