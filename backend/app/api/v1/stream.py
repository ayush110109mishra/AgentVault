import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.v1.workspaces import get_current_user
from app.database.models import Event, Run, User, Workflow, WorkspaceMember
from app.database.session import SessionLocal, get_db

router = APIRouter()

TERMINAL_RUN_STATUSES = {"completed", "failed", "cancelled"}


@router.get("/runs/{run_id}/stream")
async def stream_run_status(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Stream Run status and latest event updates via Server-Sent Events (SSE)."""
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )

    workflow = db.query(Workflow).filter(Workflow.id == run.workflow_id).first()
    if workflow is not None and workflow.workspace_id is not None:
        membership = (
            db.query(WorkspaceMember)
            .filter(
                WorkspaceMember.workspace_id == workflow.workspace_id,
                WorkspaceMember.user_id == current_user.id,
            )
            .first()
        )
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Run not found",
            )

    async def event_generator():
        while True:
            session = SessionLocal()
            try:
                current_run = session.query(Run).filter(Run.id == run_id).first()
                if current_run is None:
                    break
                latest_event = (
                    session.query(Event)
                    .filter(Event.run_id == run_id)
                    .order_by(Event.created_at.desc(), Event.id.desc())
                    .first()
                )
                payload = {
                    "run_id": current_run.id,
                    "status": current_run.status,
                    "cancel_requested": current_run.cancel_requested,
                    "result_summary": current_run.result_summary,
                    "latest_event": (
                        {
                            "id": latest_event.id,
                            "event_type": latest_event.event_type,
                            "detail": latest_event.detail,
                            "created_at": latest_event.created_at.isoformat(),
                        }
                        if latest_event is not None
                        else None
                    ),
                }
                current_status = current_run.status
            finally:
                session.close()

            yield f"data: {json.dumps(payload)}\n\n"
            if current_status in TERMINAL_RUN_STATUSES:
                break
            await asyncio.sleep(1.5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
