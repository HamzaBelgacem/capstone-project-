from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env.

    Secrets stay server-side. The frontend must never submit or store API keys.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "TESTINI AI Portfolio Intelligence Platform"
    app_env: str = "development"
    debug: bool = True
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:8000", "http://localhost:3000"])

    # Authentication / sessions
    auth_required: bool = True
    jwt_secret_key: str = "change-this-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_minutes: int = 60 * 24 * 7
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    auth_cookie_name: str = "access_token"
    refresh_cookie_name: str = "refresh_token"

    # LLM explanation layer. The LLM explains deterministic decisions only.
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    llm_required: bool = False
    llm_max_tokens: int = 1200

    # External news and sentiment systems
    newsapi_key: str | None = None
    alpha_vantage_key: str | None = None
    finnhub_key: str | None = None
    news_cache_ttl_seconds: int = 60 * 60 * 4
    news_lookback_days: int = 14
    max_news_items_per_ticker: int = 12
    enable_sentiment: bool = True
    enable_transformer_sentiment: bool = True
    finbert_model_name: str = "ProsusAI/finbert"
    distilbert_model_name: str = "distilbert-base-uncased-finetuned-sst-2-english"
    sentiment_batch_size: int = 8

    # Persistence. Use PostgreSQL in capstone/demo deployment.
    database_url: str = "sqlite:///./testini.db"
    enable_persistence: bool = True

    # Data / risk defaults
    default_benchmark_ticker: str = "SPY"
    default_risk_free_rate: float = 0.04
    min_price_observations: int = 90
    enable_market_cap_priors: bool = True

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        if value is None or value == "":
            return ["http://localhost:8000", "http://localhost:3000"]
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                import json

                parsed = json.loads(stripped)
                return [str(item) for item in parsed]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        raise TypeError("cors_origins must be a list or comma-separated string")

    @field_validator("cookie_samesite")
    @classmethod
    def validate_samesite(cls, value: str) -> str:
        normalized = value.lower().strip()
        if normalized not in {"lax", "strict", "none"}:
            raise ValueError("cookie_samesite must be one of: lax, strict, none")
        return normalized


@lru_cache
def get_settings() -> Settings:
    return Settings()
