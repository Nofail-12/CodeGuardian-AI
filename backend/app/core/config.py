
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

    DATABASE_URL: str = "postgresql+psycopg://localhost/codeguardian"

    GEMINI_API_KEY: str | None = Field(default=None, repr=False)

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


@lru_cache
def get_settings() -> Settings:
    """
    Return a cached application settings instance.
    """
    return Settings()
