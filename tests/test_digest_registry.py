from app.credentials import ApiKeyCredentialProvider
from app.core.config import settings
from app.digest.providers import DeepSeekDigestProvider, NullDigestProvider
from app.digest.registry import build_digest_provider


def test_digest_registry_uses_api_key_credential_provider(monkeypatch):
    monkeypatch.setattr(settings, "digest_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_api_key", None)
    credential_provider = ApiKeyCredentialProvider({"DEEPSEEK_API_KEY": "sk-from-provider"})

    provider = build_digest_provider(credential_provider)

    assert isinstance(provider, DeepSeekDigestProvider)
    assert provider.api_key == "sk-from-provider"


def test_digest_registry_reports_supported_api_key_locations(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "digest_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_api_key", None)
    credential_provider = ApiKeyCredentialProvider({}, default_secret_dir=tmp_path)

    provider = build_digest_provider(credential_provider)

    assert isinstance(provider, NullDigestProvider)
    assert "DEEPSEEK_API_KEY" in provider.reason
    assert "deepseek.api_key" in provider.reason
