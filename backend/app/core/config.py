from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and an optional .env file."""

    APP_NAME: str = "Mini CaseBase"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    WEAVIATE_URL: str
    WEAVIATE_API_KEY: SecretStr

    AWS_REGION: str = "eu-central-1"
    S3_BUCKET_NAME: str = ""
    AWS_PROFILE: str | None = None

    @field_validator("AWS_PROFILE", mode="before")
    @classmethod
    def _normalize_empty_aws_profile(cls, value: object) -> object:
        """Treat blank AWS_PROFILE values as unset so Boto3 uses its default chain."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
