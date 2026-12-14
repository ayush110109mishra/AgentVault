from fastapi import APIRouter

from app.api.v1.agents import router as agents_router
from app.api.v1.approvals import router as approvals_router
from app.api.v1.events import router as events_router
from app.api.v1.runs import router as runs_router
from app.api.v1.stream import router as stream_router
from app.api.v1.workflows import router as workflows_router
from app.api.v1.workspaces import router as workspaces_router

api_v1_router = APIRouter()
api_v1_router.include_router(workspaces_router, prefix="/workspaces", tags=["workspaces"])
api_v1_router.include_router(agents_router, prefix="/agents", tags=["agents"])
api_v1_router.include_router(workflows_router, prefix="/workflows", tags=["workflows"])
api_v1_router.include_router(runs_router, tags=["runs"])
api_v1_router.include_router(approvals_router, tags=["approvals"])
api_v1_router.include_router(events_router, tags=["events"])
api_v1_router.include_router(stream_router, tags=["stream"])
