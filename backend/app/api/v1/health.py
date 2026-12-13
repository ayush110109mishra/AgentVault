import os
import time
from fastapi import APIRouter

from app.schemas.health import HealthResponse

router = APIRouter()


def _build_health_response() -> HealthResponse:
    """Build the Day 2 health check payload matching /api/health."""
    return HealthResponse(
        status="ok",
        activeProvider="offline-engine",
        model="deterministic-fallback",
        isOpenWeight=True,
        providerStatus="offline",
        license="Apache-2.0",
        endpoint="local",
        details="FastAPI backend initialized",
        hasGeminiKey=bool(os.getenv("GEMINI_API_KEY")),
        registeredAgentsCount=0,
        timestamp=int(time.time() * 1000),
    )


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    """Return service and provider health status."""
    return _build_health_response()


@router.post("/health", response_model=HealthResponse)
async def post_health() -> HealthResponse:
    """Return service and provider health status (POST parity with server.ts)."""
    return _build_health_response()
