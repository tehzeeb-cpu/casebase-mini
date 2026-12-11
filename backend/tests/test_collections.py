from unittest.mock import MagicMock

from weaviate.classes.config import Configure, DataType

from app.db.collections import (
    DOCUMENT_CHUNK_COLLECTION,
    ensure_document_chunk_collection,
)


def test_ensure_document_chunk_collection_creates_when_missing() -> None:
    """Verify DocumentChunk is created with expected properties and external vectors."""
    mock_client = MagicMock()
    mock_client.collections.exists.return_value = False

    ensure_document_chunk_collection(mock_client)

    mock_client.collections.exists.assert_called_once_with(DOCUMENT_CHUNK_COLLECTION)
    mock_client.collections.create.assert_called_once()

    call_kwargs = mock_client.collections.create.call_args.kwargs
    assert call_kwargs["name"] == "DocumentChunk"

    properties = call_kwargs["properties"]
    assert len(properties) == 6
    assert [(prop.name, prop.dataType) for prop in properties] == [
        ("chunk_text", DataType.TEXT),
        ("document_id", DataType.TEXT),
        ("document_name", DataType.TEXT),
        ("page_number", DataType.INT),
        ("chunk_index", DataType.INT),
        ("s3_key", DataType.TEXT),
    ]

    assert call_kwargs["vector_config"] == Configure.Vectors.self_provided()
    assert call_kwargs["vector_config"].vectorizer.vectorizer.value == "none"
    assert call_kwargs.get("vectorizer_config") is None


def test_ensure_document_chunk_collection_skips_when_exists() -> None:
    """Verify DocumentChunk is not created or modified when it already exists."""
    mock_client = MagicMock()
    mock_client.collections.exists.return_value = True

    ensure_document_chunk_collection(mock_client)

    mock_client.collections.exists.assert_called_once_with(DOCUMENT_CHUNK_COLLECTION)
    mock_client.collections.create.assert_not_called()
    mock_client.collections.delete.assert_not_called()
