"""Document processing orchestration service."""

import logging
from typing import TypedDict

from botocore.client import BaseClient

from app.services.pdf_extractor import ExtractedPage, extract_pdf_pages
from app.storage.s3 import build_document_s3_key, download_file_from_s3

logger = logging.getLogger(__name__)


class ProcessedDocument(TypedDict):
    """Structured result returned after downloading and extracting a PDF."""

    document_id: str
    s3_key: str
    pages: list[ExtractedPage]


def process_document(
    s3_client: BaseClient,
    bucket_name: str,
    document_id: str,
) -> ProcessedDocument:
    """Download an uploaded PDF from S3 and extract its page-wise text.

    Allows ``S3DownloadError`` and ``PDFExtractionError`` to propagate so
    callers retain the original failure context.
    """
    if not document_id:
        raise ValueError("Document ID must not be empty.")

    s3_key = build_document_s3_key(document_id)
    logger.info("Processing document '%s' from S3 key '%s'.", document_id, s3_key)

    pdf_bytes = download_file_from_s3(
        s3_client=s3_client,
        bucket_name=bucket_name,
        object_key=s3_key,
    )
    pages = extract_pdf_pages(pdf_bytes)

    logger.info("Extracted %d pages for document '%s'.", len(pages), document_id)
    return {
        "document_id": document_id,
        "s3_key": s3_key,
        "pages": pages,
    }
