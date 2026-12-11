import uuid
from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest
from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import BotoCoreError, ClientError
from fastapi.testclient import TestClient

from app.api.documents import MAX_FILE_SIZE_BYTES
from app.core.config import Settings, get_settings
from app.main import app
from app.services.pdf_extractor import PDFExtractionError
from app.storage.s3 import S3DownloadError, get_s3_client

TEST_WEAVIATE_URL = "https://test-cluster.weaviate.example.com"
TEST_WEAVIATE_API_KEY = "fake-weaviate-api-key"
TEST_S3_BUCKET = "test-mini-casebase-bucket"


def _make_test_settings(s3_bucket_name: str = TEST_S3_BUCKET) -> Settings:
    """Create test settings without reading .env from disk."""
    return Settings(
        _env_file=None,
        WEAVIATE_URL=TEST_WEAVIATE_URL,
        WEAVIATE_API_KEY=TEST_WEAVIATE_API_KEY,
        AWS_REGION="eu-central-1",
        S3_BUCKET_NAME=s3_bucket_name,
    )


@pytest.fixture
def mock_s3_client() -> Iterator[MagicMock]:
    """Provide a mocked S3 client and settings override for upload tests."""
    s3_client = MagicMock()
    test_settings = _make_test_settings()
    app.dependency_overrides[get_s3_client] = lambda: s3_client
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        yield s3_client
    finally:
        app.dependency_overrides.clear()


client = TestClient(app)


def test_upload_valid_pdf(mock_s3_client: MagicMock) -> None:
    """Verify valid PDF uploads succeed, stream to S3, and return expected fields."""
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
    uploaded_payload: dict[str, bytes] = {}

    def capture_upload(file_obj, bucket, key, ExtraArgs=None) -> None:  # type: ignore[no-untyped-def]
        uploaded_payload["data"] = file_obj.read()
        uploaded_payload["bucket"] = bucket  # type: ignore[assignment]
        uploaded_payload["key"] = key  # type: ignore[assignment]
        uploaded_payload["extra_args"] = ExtraArgs  # type: ignore[assignment]

    mock_s3_client.upload_fileobj.side_effect = capture_upload

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("case_study.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 201
    body = response.json()

    parsed_uuid = uuid.UUID(body["document_id"])
    expected_key = f"documents/{parsed_uuid}/original.pdf"

    assert body == {
        "document_id": str(parsed_uuid),
        "filename": "case_study.pdf",
        "content_type": "application/pdf",
        "file_size": len(pdf_bytes),
        "status": "uploaded",
        "s3_key": expected_key,
    }
    assert "url" not in body
    assert "s3_url" not in body

    mock_s3_client.upload_fileobj.assert_called_once()
    assert uploaded_payload["data"] == pdf_bytes
    assert uploaded_payload["bucket"] == TEST_S3_BUCKET
    assert uploaded_payload["key"] == expected_key
    assert uploaded_payload["extra_args"] == {"ContentType": "application/pdf"}


def test_upload_invalid_extension(mock_s3_client: MagicMock) -> None:
    """Verify non-.pdf extensions are rejected with HTTP 400 without calling S3."""
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("notes.txt", b"%PDF-1.4 fake", "application/pdf")},
    )

    assert response.status_code == 400
    assert "extension" in response.json()["detail"].lower()
    mock_s3_client.upload_fileobj.assert_not_called()


def test_upload_invalid_mime_type(mock_s3_client: MagicMock) -> None:
    """Verify non-application/pdf content types are rejected with HTTP 400."""
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("document.pdf", b"%PDF-1.4 content", "text/plain")},
    )

    assert response.status_code == 400
    assert "content type" in response.json()["detail"].lower()
    mock_s3_client.upload_fileobj.assert_not_called()


def test_upload_invalid_pdf_signature(mock_s3_client: MagicMock) -> None:
    """Verify files lacking the %PDF- header are rejected with HTTP 400."""
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("spoofed.pdf", b"NOT_A_PDF_FILE", "application/pdf")},
    )

    assert response.status_code == 400
    assert "signature" in response.json()["detail"].lower()
    mock_s3_client.upload_fileobj.assert_not_called()


def test_upload_oversized_file(mock_s3_client: MagicMock) -> None:
    """Verify files larger than 20 MB are rejected with HTTP 413."""
    oversized_bytes = b"%PDF-1.4\n" + (b"a" * (MAX_FILE_SIZE_BYTES + 1 - 9))

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("huge.pdf", oversized_bytes, "application/pdf")},
    )

    assert response.status_code == 413
    assert "20 mb" in response.json()["detail"].lower()
    mock_s3_client.upload_fileobj.assert_not_called()


@pytest.mark.parametrize(
    "s3_error",
    [
        ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Access Denied"}},
            "PutObject",
        ),
        BotoCoreError(),
        S3UploadFailedError("Failed to upload test object to S3"),
    ],
)
def test_upload_s3_failure(
    mock_s3_client: MagicMock,
    s3_error: Exception,
) -> None:
    """Verify S3 upload errors return HTTP 502."""
    mock_s3_client.upload_fileobj.side_effect = s3_error

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("valid.pdf", b"%PDF-1.7\nbody", "application/pdf")},
    )

    assert response.status_code == 502
    assert "upload" in response.json()["detail"].lower()


def test_upload_missing_bucket_config(mock_s3_client: MagicMock) -> None:
    """Verify an unconfigured S3_BUCKET_NAME returns HTTP 500 without calling S3."""
    app.dependency_overrides[get_settings] = lambda: _make_test_settings(
        s3_bucket_name=""
    )

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("valid.pdf", b"%PDF-1.7\nbody", "application/pdf")},
    )

    assert response.status_code == 500
    mock_s3_client.upload_fileobj.assert_not_called()


def test_process_document_endpoint_success(mock_s3_client: MagicMock) -> None:
    """Verify GET /documents/{document_id}/process returns extracted pages."""
    expected_result = {
        "document_id": "doc-123",
        "s3_key": "documents/doc-123/original.pdf",
        "pages": [
            {"page_number": 1, "text": "Page one text"},
            {"page_number": 2, "text": ""},
        ],
    }

    with patch(
        "app.api.documents.process_document",
        return_value=expected_result,
    ) as mock_process:
        response = client.get("/api/v1/documents/doc-123/process")

    assert response.status_code == 200
    assert response.json() == expected_result
    mock_process.assert_called_once_with(
        s3_client=mock_s3_client,
        bucket_name=TEST_S3_BUCKET,
        document_id="doc-123",
    )


def test_process_document_endpoint_s3_download_failure(
    mock_s3_client: MagicMock,
) -> None:
    """Verify S3DownloadError maps to HTTP 502."""
    with patch(
        "app.api.documents.process_document",
        side_effect=S3DownloadError("Download failed"),
    ):
        response = client.get("/api/v1/documents/doc-123/process")

    assert response.status_code == 502
    assert "download" in response.json()["detail"].lower()


def test_process_document_endpoint_pdf_extraction_failure(
    mock_s3_client: MagicMock,
) -> None:
    """Verify PDFExtractionError maps to HTTP 422."""
    with patch(
        "app.api.documents.process_document",
        side_effect=PDFExtractionError("Invalid PDF"),
    ):
        response = client.get("/api/v1/documents/doc-123/process")

    assert response.status_code == 422
    assert "extract" in response.json()["detail"].lower()


def test_process_document_endpoint_missing_bucket_config(
    mock_s3_client: MagicMock,
) -> None:
    """Verify missing S3_BUCKET_NAME returns HTTP 500 without processing."""
    app.dependency_overrides[get_settings] = lambda: _make_test_settings(
        s3_bucket_name=""
    )

    with patch("app.api.documents.process_document") as mock_process:
        response = client.get("/api/v1/documents/doc-123/process")

    assert response.status_code == 500
    mock_process.assert_not_called()
