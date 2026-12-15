"""Конфигурация из переменных окружения (см. .env.example). Секретов в коде нет."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://metacheck:metacheck@localhost:5432/metacheck"
    # Формат: "токен1:владелец1,токен2:владелец2"
    api_tokens: str = Field(default="")
    max_upload_mb: float = 5.0
    max_rows: int = 50_000
    log_level: str = "INFO"
    app_version: str = "dev"

    def token_owners(self) -> dict[str, str]:
        pairs: dict[str, str] = {}
        for chunk in self.api_tokens.split(","):
            token, sep, owner = chunk.strip().partition(":")
            if sep and token and owner:
                pairs[token] = owner
        return pairs

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)


@lru_cache
def get_settings() -> Settings:
    return Settings()
