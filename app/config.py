"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import __version__


class HttpSettings(BaseModel):
    """Shared HTTP client knobs (one client per sync for now)."""

    timeout_connect: float = 5.0
    timeout_read: float = 30.0
    timeout_total: float = 35.0
    max_retries: int = 3
    max_concurrency: int = 4


class ProviderSettings(BaseModel):
    """Per-provider operational knobs (override via env)."""

    max_pages: int = 5
    page_size: int | None = None
    write_batch_size: int = 100
    refresh_after_hours: int = 24
    rate_limit_per_second: float | None = None
    max_concurrency: int = 4


class ProvidersSettings(BaseModel):
    """Runtime settings keyed by provider name."""

    arbeitnow: ProviderSettings = Field(default_factory=ProviderSettings)
    jobicy: ProviderSettings = Field(
        default_factory=lambda: ProviderSettings(page_size=100),
    )

    def get(self, name: str) -> ProviderSettings:
        """Return settings for a registered provider name."""
        try:
            return getattr(self, name)
        except AttributeError as exc:
            raise KeyError(name) from exc


class Settings(BaseSettings):
    """Runtime configuration for the Jobseek service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    app_name: str = "jobseek"
    app_version: str = __version__
    environment: Literal["local", "dev", "staging", "prod"] = "local"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(default_factory=list)
    http: HttpSettings = Field(default_factory=HttpSettings)
    providers: ProvidersSettings = Field(default_factory=ProvidersSettings)
    raw_store_root: str = "data/raw"
    database_url: str = "postgresql+psycopg://jobseek:jobseek@localhost:5432/jobseek"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
