from app.credentials import ApiKeyCredential, ApiKeyCredentialError, ApiKeyCredentialProvider, api_key_env_vars
from app.core.config import settings
from app.digest.providers import DeepSeekDigestProvider, DigestProvider, NullDigestProvider, OpenAICompatibleDigestProvider


NULL_PROVIDERS = {"", "null", "none", "disabled"}
GENERIC_CREDENTIAL_PROVIDER = "model"


def build_digest_provider(api_key_provider: ApiKeyCredentialProvider | None = None) -> DigestProvider:
    digest_provider = _normalize(settings.digest_provider or "null")
    if digest_provider in NULL_PROVIDERS:
        return NullDigestProvider()

    profile = _profile_name(digest_provider)
    base_url = _base_url(profile)
    model = _model_name()
    if not base_url:
        return NullDigestProvider(
            reason=(
                f"{profile} model base URL is not configured; set MODEL_BASE_URL"
                + (" or DEEPSEEK_BASE_URL" if profile == "deepseek" else "")
            )
        )
    if not model:
        return NullDigestProvider(reason=f"{profile} model name is not configured; set MODEL_NAME or DIGEST_MODEL")

    resolver = api_key_provider or ApiKeyCredentialProvider()
    try:
        credential = _resolve_credential(profile, resolver)
    except ApiKeyCredentialError as exc:
        return NullDigestProvider(reason=str(exc))
    if not credential:
        return NullDigestProvider(reason=_missing_api_key_reason(profile))

    provider_class = DeepSeekDigestProvider if profile == "deepseek" else OpenAICompatibleDigestProvider
    kwargs = {
        "api_key": credential.api_key,
        "base_url": base_url,
        "model": model,
        "timeout_seconds": settings.digest_timeout_seconds,
        "max_output_tokens": settings.digest_max_output_tokens,
    }
    if provider_class is OpenAICompatibleDigestProvider:
        kwargs["name"] = profile
    return provider_class(**kwargs)


def _normalize(value: str) -> str:
    return value.strip().lower().replace("_", "-")


def _profile_name(digest_provider: str) -> str:
    configured = settings.model_provider
    if configured:
        return _normalize(configured)
    if digest_provider in {"openai-compatible", "openai-compatible-chat", "model"}:
        return "model"
    return digest_provider


def _base_url(profile: str) -> str:
    if settings.model_base_url:
        return settings.model_base_url
    if profile == "deepseek":
        return settings.deepseek_base_url
    return ""


def _model_name() -> str:
    return settings.model_name or settings.digest_model


def _resolve_credential(profile: str, resolver: ApiKeyCredentialProvider) -> ApiKeyCredential | None:
    if settings.model_api_key:
        return ApiKeyCredential(provider=profile, api_key=settings.model_api_key, source="settings.model_api_key")
    credential = resolver.get_api_key(GENERIC_CREDENTIAL_PROVIDER)
    if credential:
        return ApiKeyCredential(provider=profile, api_key=credential.api_key, source=credential.source)
    credential = resolver.get_api_key(profile)
    if credential:
        return credential
    if profile == "deepseek" and settings.deepseek_api_key:
        return _settings_deepseek_credential()
    return None


def _missing_api_key_reason(profile: str) -> str:
    provider_env = api_key_env_vars(profile)
    provider_file = f"~/.config/wechat-LLM-wiki/secrets/{profile}.api_key"
    parts = [
        f"{profile} API key is not configured; set MODEL_API_KEY, MODEL_API_KEY_FILE",
        f"{provider_env[0]}, {provider_env[1]}",
        f"or {provider_file}",
    ]
    if profile == "deepseek":
        parts.append("or ~/.config/wechat-LLM-wiki/secrets/deepseek.api_key")
    return ", ".join(parts)


def _settings_deepseek_credential():
    return ApiKeyCredential(provider="deepseek", api_key=settings.deepseek_api_key or "", source="settings.deepseek_api_key")
