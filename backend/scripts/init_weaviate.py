"""Initialize the Weaviate schema for Mini CaseBase."""

import logging

from weaviate import WeaviateClient

from app.core.config import settings
from app.db.collections import ensure_document_chunk_collection
from app.db.weaviate import close_weaviate_client, create_weaviate_client

logger = logging.getLogger(__name__)


def init_weaviate() -> None:
    """Connect to Weaviate Cloud, ensure required collections exist, and close the client."""
    client: WeaviateClient | None = None
    try:
        client = create_weaviate_client(settings)
        ensure_document_chunk_collection(client)
        logger.info("Weaviate initialization completed successfully.")
    finally:
        close_weaviate_client(client)


def main() -> None:
    """Configure logging and run Weaviate initialization."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    init_weaviate()


if __name__ == "__main__":
    main()
