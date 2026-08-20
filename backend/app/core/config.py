from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "development"
    debug: bool = True
    app_name: str = "MEDVANTA"
    app_tagline: str = "Search. Verify. Compare. Validate."
    environment_disclaimer: str = (
        "Research / Development Environment. Not a clinically certified system."
    )
    api_v1_prefix: str = "/api/v1"

    database_url: str = "postgresql+asyncpg://medvanta:medvanta@localhost:5432/medvanta"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me-in-every-environment"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    ncbi_email: str = ""
    ncbi_api_key: str = ""
    ncbi_tool: str = "medvanta"

    pubmed_enabled: bool = True
    pmc_enabled: bool = True
    bookshelf_enabled: bool = True
    europe_pmc_enabled: bool = True
    who_enabled: bool = False
    who_base_url: str = "https://iris.who.int/server/api"
    who_public_base_url: str = "https://iris.who.int"

    llm_provider: str = "mock"
    llm_api_key: str = ""
    llm_model: str = "mock-clinical-1"
    llm_temperature: float = 0.0

    embedding_provider: str = "deterministic"
    embedding_model: str = "deterministic-hash-v1"
    embedding_dimensions: int = 384

    reranker_provider: str = "heuristic"

    mock_external_services: bool = True

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:5173"]
    )

    rate_limit_enabled: bool = True
    rate_limit_default_per_minute: int = 120
    rate_limit_auth_per_minute: int = 10
    rate_limit_search_per_minute: int = 30
    rate_limit_clinical_per_minute: int = 20
    rate_limit_reports_per_minute: int = 10

    provider_timeout_seconds: float = 20.0
    provider_max_retries: int = 3
    provider_circuit_breaker_threshold: int = 5
    provider_circuit_breaker_reset_seconds: int = 60
    provider_cache_ttl_seconds: int = 900

    min_evidence_documents: int = 2

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
