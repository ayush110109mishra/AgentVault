from contextlib import asynccontextmanager
import logging

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import FastAPI

from app.api.v1 import api_v1_router
from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage ARQ Redis pool lifecycle on startup and shutdown."""
    try:
        app.state.arq_pool = await create_pool(
            RedisSettings.from_dsn(settings.redis_url)
        )
    except Exception as exc:
        logger.warning("Could not connect to Redis at %s: %s", settings.redis_url, exc)
        app.state.arq_pool = None
    try:
        yield
    finally:
        arq_pool = getattr(app.state, "arq_pool", None)
        if arq_pool is not None:
            await arq_pool.aclose()


app = FastAPI(
    title="AgentVault API",
    version="0.1.0",
    description="AgentVault FastAPI Backend",
    lifespan=lifespan,
)

app.include_router(health_router, prefix="/api", tags=["health"])
app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/")
async def root() -> dict[str, str]:
    """Basic root endpoint."""
    return {"service": "AgentVault API", "environment": settings.environment}
