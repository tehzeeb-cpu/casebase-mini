from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import BotoCoreError, ClientError
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.storage.s3 import (
    S3DownloadError,
    close_s3_client,
    create_s3_client,
    download_file_from_s3,
    get_s3_client,
)

TEST_WEAVIATE_URL = "https://test-cluster.weaviate.example.com"
TEST_WEAVIATE_API_KEY = "fake-weaviate-api-key"


def _make_settings(
    *,
    aws_region: str = "eu-central-1",
    aws_profile: str | None = None,
) -> Settings:
    """Build a test Settings instance without loading .env from disk."""
    return Settings(
        _env_file=None,
        WEAVIATE_URL=TEST_WEAVIATE_URL,
        WEAVIATE_API_KEY=TEST_WEAVIATE_API_KEY,
        AWS_REGION=aws_region,
        AWS_PROFILE=aws_profile,
    )


def test_create_s3_client_with_profile() -> None:
    """Verify configured local AWS_PROFILE and AWS_REGION are passed to Boto3."""
    settings = _make_settings(aws_region="eu-central-1", aws_profile="mini-casebase-dev")

    with patch("app.storage.s3.boto3.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session

        client = create_s3_client(settings)

    mock_session_cls.assert_called_once_with(
        profile_name="mini-casebase-dev",
        region_name="eu-central-1",
    )
    mock_session.client.assert_called_once_with("s3", region_name="eu-central-1")
    assert client is mock_session.client.return_value


def test_create_s3_client_without_profile() -> None:
    """Verify no profile_name is passed when AWS_PROFILE is unset."""
    settings = _make_settings(aws_region="eu-west-1", aws_profile=None)

    with patch("app.storage.s3.boto3.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session

        client = create_s3_client(settings)

    mock_session_cls.assert_called_once_with(region_name="eu-west-1")
    assert "profile_name" not in mock_session_cls.call_args.kwargs
    mock_session.client.assert_called_once_with("s3", region_name="eu-west-1")
    assert client is mock_session.client.return_value


def test_create_s3_client_treats_blank_profile_as_unset() -> None:
    """Verify blank AWS_PROFILE strings normalize to None for default credentials."""
    settings = _make_settings(aws_region="eu-central-1", aws_profile="   ")

    assert settings.AWS_PROFILE is None

    with patch("app.storage.s3.boto3.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session

        create_s3_client(settings)

    mock_session_cls.assert_called_once_with(region_name="eu-central-1")
    assert "profile_name" not in mock_session_cls.call_args.kwargs
    mock_session.client.assert_called_once_with("s3", region_name="eu-central-1")


def test_get_s3_client_returns_existing_client() -> None:
    """Verify get_s3_client returns the initialized client from request.app.state."""
    existing_client = MagicMock()
    mock_request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(s3_client=existing_client))
    )

    with patch("app.storage.s3.boto3.Session") as mock_session_cls:
        client = get_s3_client(mock_request)  # type: ignore[arg-type]

    assert client is existing_client
    mock_session_cls.assert_not_called()


def test_get_s3_client_raises_when_not_initialized() -> None:
    """Verify get_s3_client raises RuntimeError when app.state.s3_client is missing."""
    mock_request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace()))

    with pytest.raises(RuntimeError, match="S3 client is not initialized."):
        get_s3_client(mock_request)  # type: ignore[arg-type]

    mock_request_none = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(s3_client=None))
    )
    with pytest.raises(RuntimeError, match="S3 client is not initialized."):
        get_s3_client(mock_request_none)  # type: ignore[arg-type]


def test_close_s3_client() -> None:
    """Verify close_s3_client closes an open client and safely ignores None."""
    mock_client = MagicMock()

    close_s3_client(mock_client)
    close_s3_client(None)

    mock_client.close.assert_called_once_with()


def test_lifespan_initializes_and_closes_s3_client() -> None:
    """Verify FastAPI lifespan creates app.state.s3_client on startup and closes it on shutdown."""
    mock_s3_client = MagicMock()
    mock_weaviate_client = MagicMock()

    with (
        patch("app.main.create_weaviate_client", return_value=mock_weaviate_client),
        patch("app.main.close_weaviate_client"),
        patch("app.main.create_s3_client", return_value=mock_s3_client) as mock_create_s3,
        patch("app.main.close_s3_client") as mock_close_s3,
    ):
        with TestClient(app) as client:
            assert app.state.s3_client is mock_s3_client
            response = client.get("/")
            assert response.status_code == 200

    mock_create_s3.assert_called_once()
    mock_close_s3.assert_called_once_with(mock_s3_client)
    assert app.state.s3_client is None


def test_download_file_from_s3_success() -> None:
    """Verify S3 download calls get_object, returns bytes, and closes body."""
    expected_bytes = b"%PDF-1.7\nsample pdf bytes"
    mock_body = MagicMock()
    mock_body.read.return_value = expected_bytes
    mock_client = MagicMock()
    mock_client.get_object.return_value = {"Body": mock_body}

    result = download_file_from_s3(
        mock_client,
        "test-casebase-bucket",
        "documents/doc-123/original.pdf",
    )

    mock_client.get_object.assert_called_once_with(
        Bucket="test-casebase-bucket",
        Key="documents/doc-123/original.pdf",
    )
    mock_body.read.assert_called_once_with()
    mock_body.close.assert_called_once_with()
    assert result == expected_bytes


@pytest.mark.parametrize(
    "s3_error",
    [
        ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": "Key does not exist"}},
            "GetObject",
        ),
        BotoCoreError(),
    ],
)
def test_download_file_from_s3_raises_chained_error(s3_error: Exception) -> None:
    """Verify ClientError and BotoCoreError are wrapped in S3DownloadError with cause."""
    mock_client = MagicMock()
    mock_client.get_object.side_effect = s3_error

    with pytest.raises(S3DownloadError, match="download file from S3") as exc_info:
        download_file_from_s3(
            mock_client,
            "test-casebase-bucket",
            "documents/doc-123/original.pdf",
        )

    assert exc_info.value.__cause__ is s3_error


def test_download_file_from_s3_closes_body_when_read_fails() -> None:
    """Verify the S3 response body is closed even if reading fails."""
    read_error = BotoCoreError()
    mock_body = MagicMock()
    mock_body.read.side_effect = read_error
    mock_client = MagicMock()
    mock_client.get_object.return_value = {"Body": mock_body}

    with pytest.raises(S3DownloadError) as exc_info:
        download_file_from_s3(
            mock_client,
            "test-casebase-bucket",
            "documents/doc-123/original.pdf",
        )

    assert exc_info.value.__cause__ is read_error
    mock_body.close.assert_called_once_with()
