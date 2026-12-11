"""PDF text extraction service using PyMuPDF."""

import logging
from typing import TypedDict

import pymupdf as fitz

logger = logging.getLogger(__name__)


class PDFExtractionError(Exception):
    """Raised when text cannot be extracted from a PDF byte stream."""


class ExtractedPage(TypedDict):
    """Extracted text payload for a single PDF page."""

    page_number: int
    text: str


def extract_pdf_pages(pdf_bytes: bytes) -> list[ExtractedPage]:
    """Extract text page by page from an in-memory PDF byte stream.

    Returns a list of dictionaries containing 1-based ``page_number`` and
    extracted ``text``. Blank pages are preserved with empty text.
    """
    if not pdf_bytes:
        raise PDFExtractionError("Cannot extract text from empty PDF input.")

    document: fitz.Document | None = None
    try:
        document = fitz.open(stream=pdf_bytes, filetype="pdf")
        pages: list[ExtractedPage] = []
        for page_number, page in enumerate(document, start=1):
            pages.append(
                {
                    "page_number": page_number,
                    "text": page.get_text("text"),
                }
            )
        return pages
    except PDFExtractionError:
        raise
    except Exception as exc:
        logger.exception("Failed to extract text from PDF bytes.")
        raise PDFExtractionError("Failed to extract text from PDF.") from exc
    finally:
        if document is not None:
            document.close()
