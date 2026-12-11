from unittest.mock import MagicMock, patch

import pymupdf as fitz
import pytest

from app.services.pdf_extractor import PDFExtractionError, extract_pdf_pages


def _build_pdf_bytes(page_texts: list[str]) -> bytes:
    """Create an in-memory PDF document from a list of per-page strings."""
    document = fitz.open()
    try:
        for text in page_texts:
            page = document.new_page()
            if text:
                page.insert_text((72, 72), text)
        return document.tobytes()
    finally:
        document.close()


def test_extract_pdf_pages_valid_multi_page() -> None:
    """Verify multi-page PDF text extraction and 1-based page numbering."""
    pdf_bytes = _build_pdf_bytes(
        [
            "First page content",
            "Second page content",
            "Third page content",
        ]
    )

    pages = extract_pdf_pages(pdf_bytes)

    assert len(pages) == 3
    assert [page["page_number"] for page in pages] == [1, 2, 3]
    assert "First page content" in pages[0]["text"]
    assert "Second page content" in pages[1]["text"]
    assert "Third page content" in pages[2]["text"]


def test_extract_pdf_pages_preserves_empty_pages() -> None:
    """Verify blank pages are preserved in order with their 1-based page number."""
    pdf_bytes = _build_pdf_bytes(["Opening page", "", "Closing page"])

    pages = extract_pdf_pages(pdf_bytes)

    assert len(pages) == 3
    assert [page["page_number"] for page in pages] == [1, 2, 3]
    assert "Opening page" in pages[0]["text"]
    assert pages[1]["text"] == ""
    assert "Closing page" in pages[2]["text"]


@pytest.mark.parametrize(
    "invalid_bytes",
    [
        b"not a pdf file at all",
        b"%PDF-1.4\ntruncated-corrupted-body",
    ],
)
def test_extract_pdf_pages_invalid_pdf(invalid_bytes: bytes) -> None:
    """Verify invalid or corrupted PDF bytes raise PDFExtractionError."""
    with pytest.raises(PDFExtractionError, match="extract text"):
        extract_pdf_pages(invalid_bytes)


def test_extract_pdf_pages_empty_input() -> None:
    """Verify empty bytes input raises PDFExtractionError."""
    with pytest.raises(PDFExtractionError, match="empty"):
        extract_pdf_pages(b"")


def test_extract_pdf_pages_closes_document_on_failure() -> None:
    """Verify the PyMuPDF document is closed even when page extraction fails."""
    mock_page = MagicMock()
    mock_page.get_text.side_effect = RuntimeError("corrupt page stream")

    mock_document = MagicMock()
    mock_document.__iter__.return_value = iter([mock_page])

    with patch("app.services.pdf_extractor.fitz.open", return_value=mock_document):
        with pytest.raises(PDFExtractionError, match="extract text"):
            extract_pdf_pages(b"%PDF-1.4\n...")

    mock_document.close.assert_called_once_with()
