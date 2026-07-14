from app.credentials import ApiKeyCredentialProvider
from app.core.config import settings
from app.digest.providers import DeepSeekDigestProvider, NullDigestProvider, OpenAICompatibleDigestProvider
from app.digest.registry import build_digest_provider


def test_digest_registry_uses_generic_model_configuration(monkeypatch):
    monkeypatch.setattr(settings, "digest_provider", "openai-compatible")
    monkeypatch.setattr(settings, "model_provider", "openrouter")
    monkeypatch.setattr(settings, "model_api_key", None)
    monkeypatch.setattr(settings, "model_base_url", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(settings, "model_name", "openrouter/free-model")
    credential_provider = ApiKeyCredentialProvider({"MODEL_API_KEY": "sk-generic"})

    provider = build_digest_provider(credential_provider)

    assert isinstance(provider, OpenAICompatibleDigestProvider)
    assert provider.name == "openrouter"
    assert provider.api_key == "sk-generic"
    assert provider.base_url == "https://openrouter.ai/api/v1"
    assert provider.model == "openrouter/free-model"


def test_digest_registry_uses_provider_specific_api_key(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "digest_provider", "openai-compatible")
    monkeypatch.setattr(settings, "model_provider", "openrouter")
    monkeypatch.setattr(settings, "model_api_key", None)
    monkeypatch.setattr(settings, "model_base_url", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(settings, "model_name", "openrouter/free-model")
    # default_secret_dir isolation: without it the provider falls back to
    # ~/.config/wechat-LLM-wiki/secrets/model.api_key on developer machines
    credential_provider = ApiKeyCredentialProvider(
        {"OPENROUTER_API_KEY": "sk-openrouter"}, default_secret_dir=tmp_path
    )

    provider = build_digest_provider(credential_provider)

    assert isinstance(provider, OpenAICompatibleDigestProvider)
    assert provider.name == "openrouter"
    assert provider.api_key == "sk-openrouter"


def test_digest_registry_uses_legacy_deepseek_api_key_credential_provider(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "digest_provider", "deepseek")
    monkeypatch.setattr(settings, "model_provider", None)
    monkeypatch.setattr(settings, "model_api_key", None)
    monkeypatch.setattr(settings, "model_base_url", None)
    monkeypatch.setattr(settings, "model_name", None)
    monkeypatch.setattr(settings, "deepseek_api_key", None)
    # default_secret_dir isolation: without it the provider falls back to
    # ~/.config/wechat-LLM-wiki/secrets/model.api_key on developer machines
    credential_provider = ApiKeyCredentialProvider(
        {"DEEPSEEK_API_KEY": "sk-from-provider"}, default_secret_dir=tmp_path
    )

    provider = build_digest_provider(credential_provider)

    assert isinstance(provider, DeepSeekDigestProvider)
    assert provider.api_key == "sk-from-provider"


def test_digest_registry_reports_generic_and_provider_api_key_locations(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "digest_provider", "openai-compatible")
    monkeypatch.setattr(settings, "model_provider", "openrouter")
    monkeypatch.setattr(settings, "model_api_key", None)
    monkeypatch.setattr(settings, "model_base_url", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(settings, "model_name", "openrouter/free-model")
    monkeypatch.setattr(settings, "deepseek_api_key", None)
    credential_provider = ApiKeyCredentialProvider({}, default_secret_dir=tmp_path)

    provider = build_digest_provider(credential_provider)

    assert isinstance(provider, NullDigestProvider)
    assert "MODEL_API_KEY" in provider.reason
    assert "OPENROUTER_API_KEY" in provider.reason
    assert "openrouter.api_key" in provider.reason


def test_digest_registry_reports_missing_generic_base_url(monkeypatch):
    monkeypatch.setattr(settings, "digest_provider", "openai-compatible")
    monkeypatch.setattr(settings, "model_provider", "openrouter")
    monkeypatch.setattr(settings, "model_api_key", "sk-generic")
    monkeypatch.setattr(settings, "model_base_url", None)
    monkeypatch.setattr(settings, "model_name", "openrouter/free-model")

    provider = build_digest_provider(ApiKeyCredentialProvider({}))

    assert isinstance(provider, NullDigestProvider)
    assert "MODEL_BASE_URL" in provider.reason
