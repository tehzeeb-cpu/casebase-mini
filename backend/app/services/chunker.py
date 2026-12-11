"""Standalone token-based text chunking service using tiktoken."""

from functools import lru_cache
from typing import TypedDict

import tiktoken

from app.services.pdf_extractor import ExtractedPage

DEFAULT_CHUNK_SIZE = 800
DEFAULT_CHUNK_OVERLAP = 100
TIKTOKEN_ENCODING_NAME = "cl100k_base"


class TextChunk(TypedDict):
    """Token-bounded text chunk with source page metadata."""

    chunk_text: str
    page_number: int
    chunk_index: int
    token_count: int


@lru_cache(maxsize=1)
def get_tokenizer(encoding_name: str = TIKTOKEN_ENCODING_NAME) -> tiktoken.Encoding:
    """Return a cached tiktoken Encoding instance."""
    return tiktoken.get_encoding(encoding_name)


def _validate_chunk_config(chunk_size: int, chunk_overlap: int) -> None:
    """Validate chunk size and overlap boundaries."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer.")
    if chunk_overlap < 0:
        raise ValueError("chunk_overlap must be non-negative.")
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")


def chunk_pages(
    pages: list[ExtractedPage],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    encoding_name: str = TIKTOKEN_ENCODING_NAME,
) -> list[TextChunk]:
    """Split extracted PDF pages into token-bounded, overlapping chunks.

    Blank or whitespace-only pages are skipped while preserving the original
    1-based ``page_number`` on remaining pages and assigning a sequential
    document-wide ``chunk_index`` starting at 0.
    """
    _validate_chunk_config(chunk_size, chunk_overlap)

    if not pages:
        return []

    tokenizer = get_tokenizer(encoding_name)
    step = chunk_size - chunk_overlap
    chunks: list[TextChunk] = []
    chunk_index = 0

    for page in pages:
        text = page["text"]
        if not text or not text.strip():
            continue

        tokens = tokenizer.encode(text, disallowed_special=())
        if not tokens:
            continue

        start = 0
        while start < len(tokens):
            end = min(start + chunk_size, len(tokens))
            chunk_tokens = tokens[start:end]
            chunk_text = tokenizer.decode(chunk_tokens)
            if chunk_text.strip():
                chunks.append(
                    {
                        "chunk_text": chunk_text,
                        "page_number": page["page_number"],
                        "chunk_index": chunk_index,
                        "token_count": len(chunk_tokens),
                    }
                )
                chunk_index += 1

            if end == len(tokens):
                break
            start += step

    return chunks
