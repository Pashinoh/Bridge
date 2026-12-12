"""Worker configuration loaded from server-side environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    worker_secret: str = "change_me_worker_secret_hex"
    ai_provider: str = "huggingface"
    ai_provider_api_key: str = ""
    ai_provider_model: str = "facebook/musicgen-small"
    ai_provider_timeout_seconds: float = 60.0
    segment_download_timeout_seconds: float = 20.0
    upload_timeout_seconds: float = 30.0


@lru_cache
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings()
