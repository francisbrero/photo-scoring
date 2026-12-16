from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Find the root .env file (two levels up from this file)
_root_env = Path(__file__).parent.parent.parent.parent / ".env"
_env_files = [".env", ".env.local"]
if _root_env.exists():
    _env_files.insert(0, str(_root_env))


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=tuple(_env_files), env_file_encoding="utf-8", extra="ignore"
    )

    # Supabase configuration
    supabase_url: str
    supabase_service_key: str
    supabase_jwt_secret: str = ""  # Only required for legacy HS256 tokens

    # OpenRouter API for inference
    openrouter_api_key: str

    # Stripe configuration
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_id_100: str = ""
    stripe_price_id_500: str = ""
    stripe_price_id_2000: str = ""

    # Application settings
    debug: bool = False
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://photo-scoring.spraiandprai.com",
    ]

    # Optional Edge workers and scheduled storage cleanup use a separate credential.
    internal_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
