from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Reads variables from .env; ignores the ones not declared here (POSTGRES_USER, etc.)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(min_length=1, max_length=100)
    # 127.0.0.1, not localhost: Ollama listens on IPv4 only and Windows tries ::1 first
    ollama_url: str = Field("http://127.0.0.1:11434", min_length=1)
    ollama_model: str = Field("llama3.2:3b", min_length=1, max_length=100)
    ollama_embed_model: str = Field("nomic-embed-text", min_length=1, max_length=100)

    @field_validator("ollama_url")
    @classmethod
    def normalize_ollama_url(cls, value: str) -> str:
        # Callers append "/api/...": a trailing slash would produce "//api/..."
        return value.strip().rstrip("/")


settings = Settings()
