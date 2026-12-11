"""Weaviate collection definitions and schema initialization helpers."""

import logging

from weaviate import WeaviateClient
from weaviate.classes.config import Configure, DataType, Property

logger = logging.getLogger(__name__)

DOCUMENT_CHUNK_COLLECTION = "DocumentChunk"

DOCUMENT_CHUNK_PROPERTIES: tuple[Property, ...] = (
    Property(name="chunk_text", data_type=DataType.TEXT),
    Property(name="document_id", data_type=DataType.TEXT),
    Property(name="document_name", data_type=DataType.TEXT),
    Property(name="page_number", data_type=DataType.INT),
    Property(name="chunk_index", data_type=DataType.INT),
    Property(name="s3_key", data_type=DataType.TEXT),
)


def ensure_document_chunk_collection(client: WeaviateClient) -> None:
    """Create the DocumentChunk collection if it does not already exist.

    Reuses the provided Weaviate client and configures the collection for
    externally supplied vectors (no built-in vectorizer). Existing collections
    are left untouched.
    """
    if client.collections.exists(DOCUMENT_CHUNK_COLLECTION):
        logger.info(
            "Collection '%s' already exists; skipping creation.",
            DOCUMENT_CHUNK_COLLECTION,
        )
        return

    logger.info("Creating collection '%s'.", DOCUMENT_CHUNK_COLLECTION)
    client.collections.create(
        name=DOCUMENT_CHUNK_COLLECTION,
        properties=list(DOCUMENT_CHUNK_PROPERTIES),
        vector_config=Configure.Vectors.self_provided(),
    )
    logger.info("Created collection '%s'.", DOCUMENT_CHUNK_COLLECTION)
