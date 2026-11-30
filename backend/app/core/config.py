from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: Literal["development", "test", "production"] = "development"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    postgres_url: str = ""
    duckdb_path: str = ":memory:"
    warehouse_dir: Path = Path("data/warehouse")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    query_limit: int = Field(default=20, ge=1, le=100)
    investigation_timeout_seconds: int = Field(default=30, ge=1, le=300)
    public_demo: bool = False

    @field_validator("cors_origins")
    @classmethod
    def restricted_origins(cls, value: list[str]) -> list[str]:
        if any(not origin.startswith(("http://", "https://")) or "*" in origin for origin in value):
            raise ValueError("CORS origins must be explicit HTTP(S) origins")
        return value

    @field_validator("postgres_url")
    @classmethod
    def postgres_only(cls, value: str) -> str:
        if value and not value.startswith("postgresql+psycopg://"):
            raise ValueError("POSTGRES_URL must use postgresql+psycopg")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
