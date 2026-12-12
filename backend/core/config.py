"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bridge_env: str = "development"
    log_level: str = "info"
    app_public_url: str = "http://localhost:5173"
    api_public_url: str = "http://localhost:8000"

    database_url: str = "postgresql+psycopg://bridge:change_me_postgres_password@localhost:5432/bridge"
    storage_root: Path = Path("/data/storage")
    max_upload_mb: int = 50

    worker_secret: str = "change_me_worker_secret_hex"
    signed_url_secret: str = "change_me_signed_url_secret_hex"
    signed_url_ttl_seconds: int = 300
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    worker_base_url: str = "http://localhost:8001"
    worker_health_timeout_seconds: float = 3.0

    ai_provider: str = "huggingface"
    ai_provider_api_key: str = ""
    ai_provider_model: str = "facebook/musicgen-small"
    ai_provider_timeout_seconds: int = 60

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    soundfont_path: Path = Path("/usr/share/sounds/sf2/FluidR3_GM.sf2")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
