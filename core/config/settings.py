from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Centralized environment configuration for Sentinel-AI.

    Note: Keep secrets in environment variables / Secret Manager; do not commit them.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Logging / GCP
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    gcp_logging_enabled: bool = Field(default=True, alias="GCP_LOGGING_ENABLED")
    gcp_project_id: str | None = Field(default=None, alias="GCP_PROJECT_ID")

    # LLM (Gemini)
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-1.5-flash", alias="GEMINI_MODEL")

    # GitHub integration
    github_token: str | None = Field(default=None, alias="GITHUB_TOKEN")
    github_api_base: str = Field(default="https://api.github.com", alias="GITHUB_API_BASE")

    # Repository backend
    history_repository_backend: str = Field(default="memory", alias="HISTORY_REPOSITORY_BACKEND")
    database_url: str | None = Field(default=None, alias="DATABASE_URL")

    # Vector DB (Chroma)
    chroma_persist_dir: str = Field(default="./.chroma", alias="CHROMA_PERSIST_DIR")
    chroma_collection_name: str = Field(default="sentinel_knowledge", alias="CHROMA_COLLECTION")

    # JWT / RSA (service authentication)
    jwt_algorithm: str = Field(default="RS256", alias="JWT_ALGORITHM")
    jwt_issuer: str = Field(default="sentinel-ai", alias="JWT_ISSUER")
    jwt_audience: str | None = Field(default=None, alias="JWT_AUDIENCE")
    jwt_private_key_pem: str | None = Field(default=None, alias="JWT_PRIVATE_KEY_PEM")
    jwt_public_key_pem: str | None = Field(default=None, alias="JWT_PUBLIC_KEY_PEM")

    jwt_access_token_expires_minutes: int = Field(default=60, alias="JWT_ACCESS_TOKEN_EXPIRES_MINUTES")

