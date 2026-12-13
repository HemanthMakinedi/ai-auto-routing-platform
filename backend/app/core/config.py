"""Centralized environment-driven configuration for AI Auto-Routing Platform."""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from `.env` and process environment."""

    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "AI Auto-Routing Platform"
    app_version: str = "0.1.0"
    app_env: str = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Database
    database_url: str = "sqlite+aiosqlite:///./auto_routing.db"
    db_echo: bool = False

    # Routing Engine Defaults
    provider_mode: Literal["mock", "live"] = "mock"
    default_router: Literal["rule_based", "scoring", "hybrid"] = "hybrid"
    shadow_router: Optional[Literal["rule_based", "scoring", "hybrid"]] = "rule_based"
    cost_weight: float = Field(default=0.35, ge=0.0, le=1.0)
    latency_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    quality_weight: float = Field(default=0.40, ge=0.0, le=1.0)
    confidence_threshold: float = Field(default=0.65, ge=0.0, le=1.0)
    routing_timeout_seconds: float = Field(default=15.0, gt=0.0, le=300.0)
    routing_max_retries: int = Field(default=2, ge=0, le=10)

    # Optional Live Provider Credentials
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> List[str]:
        """Support comma-separated strings or lists for CORS_ORIGINS."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return ["http://localhost:5173"]

    @property
    def sync_database_url(self) -> str:
        """Return synchronous SQLAlchemy URL for Alembic migrations."""
        if self.database_url.startswith("sqlite+aiosqlite://"):
            return self.database_url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        return self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
