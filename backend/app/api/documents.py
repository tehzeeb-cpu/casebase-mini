"""API endpoints for document operations."""

import logging
import uuid
from pathlib import Path

from botocore.client import BaseClient
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.config import Settings, get_settings
from app.schemas.documents import DocumentProcessResponse, DocumentUploadResponse
from app.services.document_processor import ProcessedDocument, process_document
from app.services.pdf_extractor import PDFExtractionError
from app.storage.s3 import (
    S3DownloadError,
    S3UploadError,
    build_document_s3_key,
    get_s3_client,
    upload_file_to_s3,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB
CHUNK_SIZE_BYTES = 1024 * 1024  # 1 MiB
PDF_SIGNATURE = b"%PDF-"
ALLOWED_CONTENT_TYPE = "application/pdf"


def _validate_and_measure_pdf(file: UploadFile) -> tuple[str, int]:
    """Validate uploaded PDF extension, MIME type, signature, and size.

    Returns the sanitized filename and total file size in bytes.
    """
    filename = Path((file.filename or "").strip()).name
    if not filename or Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file extension. Only .pdf files are allowed.",
        )

    if file.content_type != ALLOWED_CONTENT_TYPE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid content type. Expected application/pdf.",
        )

    file.file.seek(0)
    header = file.file.read(len(PDF_SIGNATURE))
    if header != PDF_SIGNATURE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file signature.",
        )

    total_size = len(header)
    while True:
        chunk = file.file.read(CHUNK_SIZE_BYTES)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="File exceeds maximum allowed size of 20 MB.",
            )

    file.file.seek(0)
    return filename, total_size


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    file: UploadFile = File(...),
    s3_client: BaseClient = Depends(get_s3_client),
    settings: Settings = Depends(get_settings),
) -> DocumentUploadResponse:
    """Validate an uploaded PDF document and store the original file in S3."""
    filename, file_size = _validate_and_measure_pdf(file)

    if not settings.S3_BUCKET_NAME:
        logger.error("S3_BUCKET_NAME is not configured.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Storage bucket is not configured.",
        )

    document_id = str(uuid.uuid4())
    s3_key = build_document_s3_key(document_id)

    try:
        upload_file_to_s3(
            s3_client=s3_client,
            file_obj=file.file,
            bucket_name=settings.S3_BUCKET_NAME,
            object_key=s3_key,
            content_type=ALLOWED_CONTENT_TYPE,
        )
    except S3UploadError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to upload document to storage.",
        ) from exc

    logger.info(
        "Uploaded PDF document '%s' (%d bytes) to S3 key '%s'.",
        document_id,
        file_size,
        s3_key,
    )
    return DocumentUploadResponse(
        document_id=document_id,
        filename=filename,
        content_type=ALLOWED_CONTENT_TYPE,
        file_size=file_size,
        status="uploaded",
        s3_key=s3_key,
    )


@router.get(
    "/{document_id}/process",
    response_model=DocumentProcessResponse,
    status_code=status.HTTP_200_OK,
)
def process_document_endpoint(
    document_id: str,
    s3_client: BaseClient = Depends(get_s3_client),
    settings: Settings = Depends(get_settings),
) -> ProcessedDocument:
    """Download an uploaded PDF from S3 and return extracted page-wise text."""
    if not settings.S3_BUCKET_NAME:
        logger.error("S3_BUCKET_NAME is not configured.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Storage bucket is not configured.",
        )

    try:
        return process_document(
            s3_client=s3_client,
            bucket_name=settings.S3_BUCKET_NAME,
            document_id=document_id,
        )
    except S3DownloadError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to download document from storage.",
        ) from exc
    except PDFExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Failed to extract text from PDF document.",
        ) from exc
