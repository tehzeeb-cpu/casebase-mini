"""Pydantic schemas for document endpoints."""

from pydantic import BaseModel


class DocumentUploadResponse(BaseModel):
    """Response payload returned after a PDF document is uploaded to S3."""

    document_id: str
    filename: str
    content_type: str
    file_size: int
    status: str
    s3_key: str


class ExtractedPageResponse(BaseModel):
    """Extracted text payload for a single PDF page."""

    page_number: int
    text: str


class DocumentProcessResponse(BaseModel):
    """Response payload returned after processing a PDF document."""

    document_id: str
    s3_key: str
    pages: list[ExtractedPageResponse]
