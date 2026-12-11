import logging

import weaviate
from fastapi import Request
from weaviate import WeaviateClient
from weaviate.classes.init import Auth

from app.core.config import Settings

logger = logging.getLogger(__name__)


def create_weaviate_client(settings: Settings) -> WeaviateClient:
    """Create and connect a Weaviate Cloud client using application settings."""
    logger.info("Connecting to Weaviate Cloud.")
    client = weaviate.connect_to_weaviate_cloud(
        cluster_url=settings.WEAVIATE_URL,
        auth_credentials=Auth.api_key(
            settings.WEAVIATE_API_KEY.get_secret_value()
        ),
    )
    logger.info("Connected to Weaviate Cloud.")
    return client


def close_weaviate_client(client: WeaviateClient | None) -> None:
    """Close the Weaviate client connection if it is open."""
    if client is None:
        return
    if client.is_connected():
        logger.info("Closing Weaviate client connection.")
        client.close()


def get_weaviate_client(request: Request) -> WeaviateClient:
    """FastAPI dependency returning the active Weaviate client from app state."""
    client: WeaviateClient | None = getattr(
        request.app.state, "weaviate_client", None
    )
    if client is None or not client.is_connected():
        raise RuntimeError("Weaviate client is not initialized.")
    return client
