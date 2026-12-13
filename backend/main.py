from fastapi import FastAPI

from app.api.v1 import api_v1_router
from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.core.config import settings

app = FastAPI(
    title="AgentVault API",
    version="0.1.0",
    description="AgentVault FastAPI Backend",
)

app.include_router(health_router, prefix="/api", tags=["health"])
app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/")
async def root() -> dict[str, str]:
    """Basic root endpoint."""
    return {"service": "AgentVault API", "environment": settings.environment}
