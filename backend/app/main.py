from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.core.config import Settings, get_settings, settings
from app.db.weaviate import close_weaviate_client, create_weaviate_client
from app.storage.s3 import close_s3_client, create_s3_client


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown resources for the FastAPI application."""
    app.state.weaviate_client = None
    app.state.s3_client = None
    try:
        app.state.weaviate_client = create_weaviate_client(settings)
        app.state.s3_client = create_s3_client(settings)
        yield
    finally:
        close_s3_client(getattr(app.state, "s3_client", None))
        app.state.s3_client = None
        close_weaviate_client(getattr(app.state, "weaviate_client", None))
        app.state.weaviate_client = None


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.include_router(health_router, prefix=settings.API_V1_PREFIX)
app.include_router(documents_router, prefix=settings.API_V1_PREFIX)


@app.get("/")
def read_root(app_settings: Settings = Depends(get_settings)) -> dict[str, str]:
    """Return a welcome message for the API root endpoint."""
    return {"message": f"Welcome to {app_settings.APP_NAME} API"}
