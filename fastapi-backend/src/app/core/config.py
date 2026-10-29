"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings.

    Values are loaded from environment variables. A local ``.env`` file is
    also consulted for development convenience.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "enterprise-knowledge-agent"
    environment: str = "development"
    log_level: str = "DEBUG"

    api_v1_prefix: str = "/api/v1"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "knowledge_agent"
    postgres_user: str = "knowledge"
    postgres_password: str = Field(default="CHANGE_ME", repr=False)

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    pinecone_index: str = "knowledge-dev"
    pinecone_api_key: str = Field(default="", repr=False)

    llm_provider: str = "openai"
    llm_model: str = "gpt-5-mini"
    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"
    openai_api_key: str = Field(default="", repr=False)
    openai_base_url: str = "https://api.openai.com/v1"

    # JWT Authentication
    jwt_secret_key: str = Field(default="CHANGE_ME_IN_PRODUCTION", repr=False)
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    # Evidence scoring weights (configurable per Phase 1 spec)
    evidence_authority_weight: float = 1.0
    evidence_freshness_weight: float = 1.0
    evidence_relevance_weight: float = 1.0
    evidence_specificity_weight: float = 1.0
    evidence_corroboration_weight: float = 1.0
    evidence_version_validity_weight: float = 1.0

    # Agent configuration
    agent_max_verification_iterations: int = 3
    agent_retrieval_top_k: int = 10

    # --- Observability (Phase 6.3) ---
    # Enable OpenTelemetry tracing/metrics. Off in local dev by default so the
    # auto-instrumentation doesn't talk to a collector that isn't running.
    otel_enabled: bool = False
    # OTLP endpoint for the GKE-managed Cloud Operations collector. On GKE the
    # well-known internal endpoint is `google-cloud-otel-collector.googleapis.com:443`.
    otel_exporter_endpoint: str = "google-cloud-otel-collector.googleapis.com:443"
    otel_service_name: str = "enterprise-knowledge-agent"
    # Cloud Trace sampling ratio (0.0-1.0). 1.0 = trace every request.
    otel_trace_sample_ratio: float = 1.0
    # Prometheus metrics endpoint path exposed by /metrics
    metrics_enabled: bool = False
    metrics_path: str = "/metrics"

    # --- Security (Phase 6.4) ---
    # Comma-separated list of allowed CORS origins, e.g.
    # "http://localhost:3000,https://app.example.com". Empty = same-origin only.
    cors_allowed_origins: str = ""
    # Comma-separated list of HTTP methods allowed for CORS preflight.
    cors_allowed_methods: str = "*"
    # Comma-separated list of headers allowed for CORS preflight.
    cors_allowed_headers: str = "*"
    # Rate limits (requests per window). Auth endpoints are the only ones
    # rate-limited (brute-force protection); LLM/query endpoints stay unlimited.
    auth_rate_limit_per_minute: int = 10
    # Prompt-injection scan: detect + warn (non-blocking) on retrieved chunks.
    injection_scan_enabled: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse the comma-separated CORS origins into a list."""
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def cors_method_list(self) -> list[str]:
        """Parse the comma-separated CORS methods into a list."""
        return [m.strip() for m in self.cors_allowed_methods.split(",") if m.strip()]

    @property
    def cors_header_list(self) -> list[str]:
        """Parse the comma-separated CORS headers into a list."""
        return [h.strip() for h in self.cors_allowed_headers.split(",") if h.strip()]

    @property
    def database_url(self) -> str:
        """Build the async SQLAlchemy database URL."""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        """Build the Redis connection URL."""
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()
