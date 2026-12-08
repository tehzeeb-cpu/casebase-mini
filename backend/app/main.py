from fastapi import Depends, FastAPI

from app.api.health import router as health_router
from app.core.config import Settings, get_settings, settings

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
)

app.include_router(health_router, prefix=settings.API_V1_PREFIX)


@app.get("/")
def read_root(app_settings: Settings = Depends(get_settings)) -> dict[str, str]:
    """Return a welcome message for the API root endpoint."""
    return {"message": f"Welcome to {app_settings.APP_NAME} API"}
