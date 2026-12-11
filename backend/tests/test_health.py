from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from app.core.config import Settings, get_settings
from app.main import app

client = TestClient(app)

TEST_WEAVIATE_URL = "https://test-cluster.weaviate.example.com"
TEST_WEAVIATE_API_KEY = "fake-weaviate-api-key"


def test_read_root() -> None:
    """Verify the root endpoint returns HTTP 200 and the welcome message."""
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": "Welcome to Mini CaseBase API"}


def test_health_check() -> None:
    """Verify the health endpoint returns HTTP 200 and expected metadata."""
    settings = get_settings()
    response = client.get(f"{settings.API_V1_PREFIX}/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }


def test_default_configuration() -> None:
    """Verify default configuration values and FastAPI metadata."""
    settings = Settings(
        _env_file=None,
        WEAVIATE_URL=TEST_WEAVIATE_URL,
        WEAVIATE_API_KEY=TEST_WEAVIATE_API_KEY,
    )

    assert settings.APP_NAME == "Mini CaseBase"
    assert settings.APP_VERSION == "1.0.0"
    assert settings.ENVIRONMENT == "development"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.AWS_REGION == "eu-central-1"
    assert settings.S3_BUCKET_NAME == ""
    assert settings.AWS_PROFILE is None
    assert app.title == settings.APP_NAME
    assert app.version == settings.APP_VERSION


def test_configuration_from_environment(monkeypatch: MonkeyPatch) -> None:
    """Verify settings can be overridden via environment variables."""
    monkeypatch.setenv("APP_NAME", "Mini CaseBase Test")
    monkeypatch.setenv("APP_VERSION", "2.0.0")
    monkeypatch.setenv("ENVIRONMENT", "testing")
    monkeypatch.setenv("API_V1_PREFIX", "/api/v2")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("S3_BUCKET_NAME", "test-casebase-bucket")
    monkeypatch.setenv("AWS_PROFILE", "local-dev-profile")

    settings = Settings(
        _env_file=None,
        WEAVIATE_URL=TEST_WEAVIATE_URL,
        WEAVIATE_API_KEY=TEST_WEAVIATE_API_KEY,
    )

    assert settings.APP_NAME == "Mini CaseBase Test"
    assert settings.APP_VERSION == "2.0.0"
    assert settings.ENVIRONMENT == "testing"
    assert settings.API_V1_PREFIX == "/api/v2"
    assert settings.AWS_REGION == "us-east-1"
    assert settings.S3_BUCKET_NAME == "test-casebase-bucket"
    assert settings.AWS_PROFILE == "local-dev-profile"


def test_health_check_uses_settings_dependency() -> None:
    """Verify the health endpoint reads metadata from the injected Settings."""
    custom_settings = Settings(
        _env_file=None,
        APP_NAME="Custom CaseBase",
        APP_VERSION="0.2.0",
        ENVIRONMENT="staging",
        WEAVIATE_URL=TEST_WEAVIATE_URL,
        WEAVIATE_API_KEY=TEST_WEAVIATE_API_KEY,
    )
    app.dependency_overrides[get_settings] = lambda: custom_settings
    try:
        response = client.get(f"{get_settings().API_V1_PREFIX}/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "Custom CaseBase",
        "version": "0.2.0",
        "environment": "staging",
    }
