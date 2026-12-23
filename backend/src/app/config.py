import os

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/opportunity_radar"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Reddit
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "OpportunityRadar/0.1"

    # V2EX
    v2ex_token: str = ""

    # Jike (即刻)
    jike_refresh_token: str = ""

    # GitHub (optional — 60 req/hr without token, 5000/hr with)
    github_token: str = ""

    # Stack Overflow (optional — 300 req/day without key, 10000/day with)
    stackoverflow_api_key: str = ""

    # Product Hunt (required for PH collector)
    producthunt_token: str = ""

    # RSS / RSSHub
    rsshub_url: str = "https://rsshub.app"

    # HTTP proxy for accessing blocked sites (Reddit, etc.)
    # e.g. "http://127.0.0.1:7890" or "socks5://127.0.0.1:1080"
    http_proxy: str = ""

    # Xiaohongshu (小红书)
    xiaohongshu_cookie: str = ""

    # Twitter/X (TwitterAPI.io)
    twitter_api_key: str = ""

    # SAM.gov public Contract Opportunities API (optional; public API key)
    sam_gov_api_key: str = ""

    # LLM
    deepseek_api_key: str = ""
    qwen_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    default_llm_provider: str = "qwen"
    fallback_llm_provider: str = "deepseek"

    # Embedding (OpenAI-compatible; shares OPENAI_API_KEY with GPT)
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1024
    embedding_batch_size: int = 10
    embedding_concurrency: int = 5

    # Pipeline clustering gate
    max_analysis_clusters: int = 30

    # LLM concurrency limits
    stage1_concurrency: int = 200       # Stage 1 filter: chunk-level concurrency (fast model)
    stage2_naming_concurrency: int = 15  # Stage 2 cluster naming (fast model)
    stage3_evidence_concurrency: int = 30  # Stage 3 evidence extraction (fast model)
    stage3_fast_score_concurrency: int = 30  # Stage 3 quick scoring (fast model)
    stage3_research_concurrency: int = 15  # Stage 3 market research (standard model, has web_search)
    stage3_deep_concurrency: int = 15    # Stage 3 deep analysis / synthesis (standard model)

    # Invite code (empty = open registration)
    invite_code: str = ""
    require_invite_code: bool = False  # True = invite code required; False = open registration

    # JWT Auth
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    # Cookie
    cookie_secure: bool = False  # True in production (HTTPS)
    cookie_domain: str = ""  # e.g. ".yourdomain.com" in production

    # Langfuse observability (empty = disabled)
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Alibaba Cloud DirectMail
    aliyun_dm_access_key_id: str = ""
    aliyun_dm_access_key_secret: str = ""
    aliyun_dm_sender: str = ""  # e.g. noreply@yourdomain.com
    aliyun_dm_sender_name: str = "Opportunity Radar"

    # Frontend URL (for email links)
    frontend_url: str = "http://localhost:5173"

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Nightly pipeline
    nightly_pipeline_hour: int = 3          # Beijing time
    nightly_pipeline_minute: int = 0
    nightly_pipeline_timezone: str = "Asia/Shanghai"
    nightly_fan_out_concurrency: int = 5
    nightly_max_retries: int = 3
    nightly_retry_interval_minutes: int = 10
    nightly_dormant_days: int = 7           # skip users inactive for this many days
    nightly_stale_timeout_minutes: int = 40 # mark stuck runs as failed after this
    nightly_email_hour: int = 7             # hour to send report emails (Beijing time)

    # Tracked opportunity refresh
    tracked_refresh_hour: int = 4
    tracked_refresh_minute: int = 30
    tracked_refresh_concurrency: int = 10
    tracked_refresh_similarity_threshold: float = 0.75

    # Per-stage timeouts (minutes) — generous to survive rate limiting
    stage_timeout_collecting: int = 30
    stage_timeout_filtering: int = 30
    stage_timeout_clustering: int = 30
    stage_timeout_research: int = 30
    stage_timeout_per_user: int = 45
    nightly_pipeline_timeout_minutes: int = 240  # 4h total budget

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()

# Default language for fallbacks when user.language is missing/null
DEFAULT_LANGUAGE = "zh"

# Fail fast if JWT secret is the insecure default
if settings.jwt_secret_key == "change-me-in-production":
    raise RuntimeError(
        "FATAL: JWT_SECRET_KEY is set to the insecure default. "
        "Set a strong secret in your .env file before starting the server. "
        "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(32))\""
    )


# ── Timezone helpers ──────────────────────────────────────────
# The business timezone matches the nightly scheduler: Asia/Shanghai (UTC+8).
# Using fixed offset avoids a zoneinfo dependency and China has no DST.
from datetime import datetime, timezone, timedelta, date as _date

_BEIJING_TZ = timezone(timedelta(hours=8))


def beijing_now() -> datetime:
    """Current datetime in Beijing timezone (UTC+8)."""
    return datetime.now(_BEIJING_TZ)


def beijing_today() -> _date:
    """Current date in Beijing timezone."""
    return beijing_now().date()


# Sync Langfuse vars to os.environ so the SDK can discover them
if settings.langfuse_public_key:
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_HOST", settings.langfuse_host)
