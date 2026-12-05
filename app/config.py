from typing import Literal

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
    # CPU-only llama3.2:3b needs 10 to 30 s per answer; past this the call fails instead of hanging
    llm_timeout_seconds: float = Field(90.0, gt=0, le=600)
    # Below this confidence the decision goes to a human in Action Center
    triage_confidence_threshold: float = Field(0.7, ge=0, le=1)
    triage_prompt_version: str = Field("v2", min_length=1, max_length=20)
    # pipeline: one retrieval and one LLM call. agent: hand-written tool-calling loop. See D15
    triage_strategy: Literal["pipeline", "agent", "langgraph"] = "pipeline"
    agent_max_steps: int = Field(3, ge=1, le=10)
    agent_max_seconds: float = Field(120.0, gt=0, le=600)

    @field_validator("ollama_url")
    @classmethod
    def normalize_ollama_url(cls, value: str) -> str:
        # Callers append "/api/...": a trailing slash would produce "//api/..."
        return value.strip().rstrip("/")


settings = Settings()
