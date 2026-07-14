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
    # Stage B semantic linker (docs/DIGEST_LAYER_REDESIGN.md §4.2): the
    # probe showed sound judgment but unstable JSON output, so the link
    # call runs at the validate-and-retry tier before degrading to the
    # deterministic string matcher.
    digest_link_enabled: bool = True
    digest_link_attempts: int = 3
    digest_link_max_output_tokens: int = 3000
    # Mentions per link call. 20 is the envelope the 2026-07-14 compliance
    # probe validated; a book's ~100 merged candidates in one call overflow
    # max_tokens and the JSON truncates. Batches fail independently.
    digest_link_batch_size: int = 20
    # P-D3.3: merge-draft calls per source per generate request — a cost
    # ceiling, not a quality knob (§4.3).
    digest_max_merge_drafts: int = 5
    # P-D3.5: run the full lint automatically every N successful ingests
    # (drift is the dominant production failure mode). 0 disables.
    lint_every_n_ingests: int = 5
    lint_stale_days: int = 90
    # Below this page count the whole (domain-scoped) namespace is injected;
    # above it the deterministic token/alias-overlap shortlist kicks in.
    digest_link_namespace_cap: int = 200
    # Controlled domain vocabulary (§4.7): "name:描述" pairs. Adding or
    # renaming a domain is a human decision made here, never by the LLM.
    # Empty string disables the domain layer (flat wiki, legacy behavior).
    wiki_domains: str = "finance:金融投资与经济学,relationship:婚恋与亲密关系,tech:技术与工程"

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
