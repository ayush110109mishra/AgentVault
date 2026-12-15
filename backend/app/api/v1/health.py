import os
import time
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.database.models import Agent
from app.database.session import get_db
from app.schemas.health import HealthResponse
from main import limiter

router = APIRouter()


def _build_health_response(registered_agents_count: int) -> HealthResponse:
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
        registeredAgentsCount=registered_agents_count,
        timestamp=int(time.time() * 1000),
    )


@router.get("/health", response_model=HealthResponse)
@limiter.limit("60/minute")
async def get_health(
    request: Request,
    db: Session = Depends(get_db),
) -> HealthResponse:
    """Return service and provider health status."""
    return _build_health_response(db.query(Agent).count())


@router.post("/health", response_model=HealthResponse)
@limiter.limit("60/minute")
async def post_health(
    request: Request,
    db: Session = Depends(get_db),
) -> HealthResponse:
    """Return service and provider health status (POST parity with server.ts)."""
    return _build_health_response(db.query(Agent).count())
