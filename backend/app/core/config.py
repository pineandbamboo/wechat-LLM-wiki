from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "dev"
    database_url: str = "sqlite:///./data/app.db"
    knowledge_base_root: Path = Path("../knowledge-base")
    request_timeout_seconds: int = 20
    document_max_file_size_bytes: int = 50 * 1024 * 1024

    digest_provider: str = "deepseek"
    model_provider: str | None = None
    model_api_key: str | None = None
    model_base_url: str | None = None
    model_name: str | None = None
    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    digest_model: str = "deepseek-v4-pro"
    digest_timeout_seconds: int = 120
    # Long-document deep digest: content above the threshold is split into
    # heading-aware chunks, digested per chunk, then synthesized into a
    # document-level outline. Costs roughly (chunks + 1) model calls.
    digest_chunk_threshold_chars: int = 12000
    digest_chunk_chars: int = 6000
    digest_max_chunks: int = 24
    digest_max_output_tokens: int = 6000
    digest_max_candidates_per_kind: int = 50
    digest_concurrency: int = 3
    # In chunked digests of 3+ chunks, an entity mentioned in only one
    # chunk is treated as incidental (e.g. a passing character name).
    digest_entity_min_chunks: int = 2

    weknora_base_url: str | None = None
    weknora_api_key: str | None = None
    weknora_knowledge_base_id: str | None = None
    sync_sinks: str = ""

    archivebox_base_url: str | None = None
    archivebox_api_key: str | None = None

    wechat_browser_fallback_enabled: bool = True
    wechat_fetch_strategies: str = "httpx,playwright_ephemeral,playwright_persistent,chrome_cdp"
    wechat_browser_timeout_seconds: int = 30
    wechat_browser_executable_path: Path | None = None
    wechat_browser_headless: bool = True
    wechat_browser_profile_dir: Path | None = None
    wechat_cdp_url: str | None = None

settings = Settings()
