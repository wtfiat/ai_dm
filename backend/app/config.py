from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AI_DM_", extra="ignore", enable_decoding=False)

    app_name: str = "AI Dungeon Master"
    host: str = "0.0.0.0"
    port: int = 8010
    debug: bool = True
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/ai_dm"
    ollama_base_url: str = "http://localhost:11434"
    reasoning_model: str = "ollama/qwen3:14b"
    narration_model: str = "ollama/qwen3:8b"
    embedding_model: str = "ollama/mxbai-embed-large"
    embedding_dimension: int = 1024
    memory_limit: int = 6
    recent_event_limit: int = 8
    eval_models: list[str] = Field(default_factory=lambda: ["ollama/qwen3:14b", "ollama/qwen3:8b"])

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return []

    @field_validator("eval_models", mode="before")
    @classmethod
    def parse_eval_models(cls, value: Any) -> list[str]:
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return []


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
