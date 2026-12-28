
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Central application configuration.
    Values are loaded from environment variables
    or the .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_ignore_empty=True,
    )

    APP_NAME: str = "CodeGuardian AI"
    
    APP_DESCRIPTION: str = (
    "AI-powered Code Review and Software Testing Assistant API"
    )

    APP_VERSION: str = "0.1.0"

    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_URL: str = "http://127.0.0.1:3000"

    DATABASE_URL: str = "postgresql+psycopg://localhost/codeguardian"

    GEMINI_API_KEY: str | None = Field(default=None, repr=False)
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GEMINI_FALLBACK_MODEL: str | None = "gemini-3.7-flash"

    GITHUB_CLIENT_ID: str | None = None
    GITHUB_CLIENT_SECRET: str | None = Field(
        default=None,
        repr=False,
    )

    # JWT authentication
    JWT_SECRET_KEY: str = Field(
        default="",
        repr=False,
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # GitHub OAuth
    GITHUB_REDIRECT_URI: str = (
        "http://127.0.0.1:8000/api/v1/auth/callback"
    )

    GITHUB_TOKEN_ENCRYPTION_KEY: str = Field(
        default="",
        repr=False,
    )

    # Docker test sandbox
    SANDBOX_EXECUTION_TIMEOUT_SECONDS: int = Field(
        default=30,
        ge=1,
        le=120,
    )

    SANDBOX_MEMORY_LIMIT: str = "256m"

    SANDBOX_CPU_LIMIT: float = Field(
        default=0.5,
        gt=0,
        le=2.0,
    )

    SANDBOX_PIDS_LIMIT: int = Field(
        default=64,
        ge=1,
        le=128,
    )

    SANDBOX_MAX_OUTPUT_BYTES: int = Field(
        default=1_000_000,
        ge=1024,
        le=5_000_000,
    )


@lru_cache
def get_settings() -> Settings:
    """
    Return a cached application settings instance.
    """
    return Settings()
