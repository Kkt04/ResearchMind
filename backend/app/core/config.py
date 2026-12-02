from typing import Annotated, List
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    # Application
    app_name: str = "ResearchMind API"
    app_env: str = "development"
    log_level: str = "INFO"

    # LLM Providers (Anthropic Claude primary, optional Groq fallback)
    llm_provider: str = "auto"  # "anthropic" | "groq" | "auto"
    anthropic_api_key: str = ""
    llm_model: str = "claude-3-5-sonnet-latest"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    llm_timeout_seconds: float = 45.0
    llm_max_retries: int = 2

    # MongoDB (Primary Application Database)
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "researchmind"
    mongodb_server_selection_timeout_ms: int = 5000
    mongodb_connect_timeout_ms: int = 5000

    # Cognee (Knowledge Graph + Vector Memory)
    cognee_enabled: bool = True
    cognee_api_key: str = ""
    cognee_data_dir: str = "./data/cognee/data"
    cognee_system_dir: str = "./data/cognee/system"

    # Security & CORS
    cors_origins: Annotated[List[str], NoDecode] = ["http://localhost:8080", "http://localhost:3000"]

    # Rate Limiting & Query Cache
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 60
    rate_limit_window_seconds: int = 60
    cache_ttl_seconds: int = 300
    cache_max_entries: int = 128

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                import json
                return json.loads(v)
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    def resolved_llm_provider(self) -> str:
        provider = (self.llm_provider or "auto").lower()
        if provider in ("anthropic", "groq"):
            return provider
        if self.anthropic_api_key:
            return "anthropic"
        if self.groq_api_key:
            return "groq"
        return "anthropic"


settings = Settings()
