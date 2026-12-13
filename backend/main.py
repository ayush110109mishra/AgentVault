from fastapi import FastAPI

from app.api.v1.health import router as health_router
from app.core.config import settings

app = FastAPI(
    title="AgentVault API",
    version="0.1.0",
    description="AgentVault FastAPI Backend",
)

app.include_router(health_router, prefix="/api", tags=["health"])


@app.get("/")
async def root() -> dict[str, str]:
    """Basic root endpoint."""
    return {"service": "AgentVault API", "environment": settings.environment}
