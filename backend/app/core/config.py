"""Application settings loaded from environment via pydantic-settings."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AnyUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Runtime
    env: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"

    # Database — defaults to SQLite for zero-infra dev. Switch to Postgres URL in prod.
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    database_pool_size: int = 10
    database_max_overflow: int = 10
    auto_create_tables: bool = True  # dev: create_all on startup; prod: leave to Alembic

    # Redis — empty string disables; cache + queue fall back to in-memory.
    redis_url: str = ""

    # Auth
    nextauth_secret: str = Field(..., min_length=8)
    cors_origins: str = "http://localhost:3000"

    # LiveKit
    livekit_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""

    # Google Realtime
    google_api_key: str = ""

    # NVIDIA Kimi
    nvidia_api_key: str = ""
    nvidia_endpoint: AnyUrl = AnyUrl("https://integrate.api.nvidia.com/v1/chat/completions")
    nvidia_model: str = "moonshotai/kimi-k2-instruct-0905"

    # Recording
    egress_output_dir: str = "./recordings"
    artifact_max_bytes: int = 314_572_800
    artifact_max_duration_seconds: int = 7200

    # External jobs
    rapidapi_key: str = ""
    rapidapi_host: str = "jsearch.p.rapidapi.com"
    jobs_cache_ttl_seconds: int = 300

    # Observability
    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "interview-backend"
    prometheus_enabled: bool = True

    # Agent
    agent_name: str = ""
    interview_config_timeout_seconds: float = 15.0

    @field_validator("cors_origins")
    @classmethod
    def _strip_origins(cls, v: str) -> str:
        return ",".join(o.strip() for o in v.split(",") if o.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [o for o in self.cors_origins.split(",") if o]

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def redis_enabled(self) -> bool:
        return bool(self.redis_url)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
