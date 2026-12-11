from unittest.mock import MagicMock, patch

import pytest

from app.services.document_processor import process_document
from app.services.pdf_extractor import PDFExtractionError
from app.storage.s3 import S3DownloadError


def test_process_document_success() -> None:
    """Verify document processing downloads PDF from S3 and extracts pages."""
    mock_s3_client = MagicMock()
    sample_pdf_bytes = b"%PDF-1.7\nsample"
    expected_pages = [
        {"page_number": 1, "text": "First page"},
        {"page_number": 2, "text": "Second page"},
    ]

    with (
        patch(
            "app.services.document_processor.download_file_from_s3",
            return_value=sample_pdf_bytes,
        ) as mock_download,
        patch(
            "app.services.document_processor.extract_pdf_pages",
            return_value=expected_pages,
        ) as mock_extract,
    ):
        result = process_document(
            s3_client=mock_s3_client,
            bucket_name="test-casebase-bucket",
            document_id="doc-123",
        )

    mock_download.assert_called_once_with(
        s3_client=mock_s3_client,
        bucket_name="test-casebase-bucket",
        object_key="documents/doc-123/original.pdf",
    )
    mock_extract.assert_called_once_with(sample_pdf_bytes)
    assert result == {
        "document_id": "doc-123",
        "s3_key": "documents/doc-123/original.pdf",
        "pages": expected_pages,
    }


def test_process_document_propagates_s3_download_error() -> None:
    """Verify S3DownloadError propagates without invoking PDF extraction."""
    mock_s3_client = MagicMock()

    with (
        patch(
            "app.services.document_processor.download_file_from_s3",
            side_effect=S3DownloadError("S3 download failed"),
        ) as mock_download,
        patch("app.services.document_processor.extract_pdf_pages") as mock_extract,
    ):
        with pytest.raises(S3DownloadError, match="S3 download failed"):
            process_document(
                s3_client=mock_s3_client,
                bucket_name="test-casebase-bucket",
                document_id="doc-456",
            )

    mock_download.assert_called_once_with(
        s3_client=mock_s3_client,
        bucket_name="test-casebase-bucket",
        object_key="documents/doc-456/original.pdf",
    )
    mock_extract.assert_not_called()


def test_process_document_propagates_pdf_extraction_error() -> None:
    """Verify PDFExtractionError propagates when downloaded PDF cannot be parsed."""
    mock_s3_client = MagicMock()
    corrupt_bytes = b"not a valid pdf"

    with (
        patch(
            "app.services.document_processor.download_file_from_s3",
            return_value=corrupt_bytes,
        ) as mock_download,
        patch(
            "app.services.document_processor.extract_pdf_pages",
            side_effect=PDFExtractionError("Invalid PDF bytes"),
        ) as mock_extract,
    ):
        with pytest.raises(PDFExtractionError, match="Invalid PDF bytes"):
            process_document(
                s3_client=mock_s3_client,
                bucket_name="test-casebase-bucket",
                document_id="doc-789",
            )

    mock_download.assert_called_once_with(
        s3_client=mock_s3_client,
        bucket_name="test-casebase-bucket",
        object_key="documents/doc-789/original.pdf",
    )
    mock_extract.assert_called_once_with(corrupt_bytes)
