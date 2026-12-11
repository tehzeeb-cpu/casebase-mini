import pytest

from app.services.chunker import (
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    TIKTOKEN_ENCODING_NAME,
    chunk_pages,
    get_tokenizer,
)
from app.services.pdf_extractor import ExtractedPage


def _build_token_text(num_tokens: int, prefix: str = "token") -> str:
    """Build deterministic text with a predictable number of cl100k_base tokens."""
    return " ".join(f"{prefix}{i}" for i in range(num_tokens))


def test_chunk_pages_single_short_page() -> None:
    """Verify a page shorter than chunk_size produces one chunk with exact metadata."""
    pages: list[ExtractedPage] = [
        {"page_number": 1, "text": "Short legal summary on page one."}
    ]

    chunks = chunk_pages(pages)

    assert len(chunks) == 1
    assert chunks[0]["page_number"] == 1
    assert chunks[0]["chunk_index"] == 0
    assert chunks[0]["chunk_text"] == "Short legal summary on page one."
    assert 0 < chunks[0]["token_count"] < DEFAULT_CHUNK_SIZE


def test_chunk_pages_single_long_page_multiple_chunks_and_limits() -> None:
    """Verify a long page splits into multiple chunks respecting DEFAULT_CHUNK_SIZE."""
    tokenizer = get_tokenizer(TIKTOKEN_ENCODING_NAME)
    long_text = _build_token_text(1000)
    total_tokens = len(tokenizer.encode(long_text))
    assert total_tokens > DEFAULT_CHUNK_SIZE

    chunks = chunk_pages([{"page_number": 1, "text": long_text}])

    assert len(chunks) > 1
    assert [chunk["chunk_index"] for chunk in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk["page_number"] == 1
        assert 0 < chunk["token_count"] <= DEFAULT_CHUNK_SIZE
        assert len(tokenizer.encode(chunk["chunk_text"])) == chunk["token_count"]


def test_chunk_pages_overlap_between_consecutive_chunks() -> None:
    """Verify consecutive chunks on the same page overlap by chunk_overlap tokens."""
    tokenizer = get_tokenizer(TIKTOKEN_ENCODING_NAME)
    text = _build_token_text(900)
    source_tokens = tokenizer.encode(text)

    chunks = chunk_pages(
        [{"page_number": 1, "text": text}],
        chunk_size=DEFAULT_CHUNK_SIZE,
        chunk_overlap=DEFAULT_CHUNK_OVERLAP,
    )

    assert len(chunks) >= 2
    step = DEFAULT_CHUNK_SIZE - DEFAULT_CHUNK_OVERLAP
    first_tokens = tokenizer.encode(chunks[0]["chunk_text"])
    second_tokens = tokenizer.encode(chunks[1]["chunk_text"])

    assert first_tokens == source_tokens[:DEFAULT_CHUNK_SIZE]
    assert second_tokens == source_tokens[step : step + len(second_tokens)]
    assert first_tokens[-DEFAULT_CHUNK_OVERLAP:] == second_tokens[:DEFAULT_CHUNK_OVERLAP]


def test_chunk_pages_preserves_page_numbers_and_sequential_indexes() -> None:
    """Verify page numbers are preserved and chunk_index increments across pages."""
    pages: list[ExtractedPage] = [
        {"page_number": 1, "text": _build_token_text(500, prefix="p1_")},
        {"page_number": 2, "text": "Brief note on page two."},
        {"page_number": 3, "text": _build_token_text(500, prefix="p3_")},
    ]

    chunks = chunk_pages(pages)

    page_numbers = [chunk["page_number"] for chunk in chunks]
    assert page_numbers[0] == 1
    assert 2 in page_numbers
    assert page_numbers[-1] == 3
    assert page_numbers == sorted(page_numbers)
    assert [chunk["chunk_index"] for chunk in chunks] == list(range(len(chunks)))


def test_chunk_pages_skips_blank_and_whitespace_pages() -> None:
    """Verify blank or whitespace-only pages produce no chunks without shifting numbers."""
    pages: list[ExtractedPage] = [
        {"page_number": 1, "text": "Page one text."},
        {"page_number": 2, "text": ""},
        {"page_number": 3, "text": "   \n\t  "},
        {"page_number": 4, "text": "Page four text."},
    ]

    chunks = chunk_pages(pages)

    assert len(chunks) == 2
    assert chunks[0] == {
        "chunk_text": "Page one text.",
        "page_number": 1,
        "chunk_index": 0,
        "token_count": chunks[0]["token_count"],
    }
    assert chunks[1] == {
        "chunk_text": "Page four text.",
        "page_number": 4,
        "chunk_index": 1,
        "token_count": chunks[1]["token_count"],
    }


def test_chunk_pages_empty_input_returns_empty_list() -> None:
    """Verify empty page input returns an empty list."""
    assert chunk_pages([]) == []


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (0, 0),
        (-10, 0),
        (100, -1),
        (100, 100),
        (100, 150),
    ],
)
def test_chunk_pages_invalid_config_raises_value_error(
    chunk_size: int,
    chunk_overlap: int,
) -> None:
    """Verify invalid chunk_size or chunk_overlap raises ValueError."""
    with pytest.raises(ValueError):
        chunk_pages(
            [{"page_number": 1, "text": "Sample text."}],
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
