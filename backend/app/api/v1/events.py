from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.workspaces import get_current_user
from app.database.models import Event, Run, User, Workflow, WorkspaceMember
from app.database.session import get_db
from app.schemas.event import EventOut

router = APIRouter()


@router.get("/runs/{run_id}/events", response_model=list[EventOut])
def list_run_events(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Event]:
    """List all persisted events for a run ordered oldest first."""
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

    return (
        db.query(Event)
        .filter(Event.run_id == run_id)
        .order_by(Event.created_at.asc(), Event.id.asc())
        .all()
    )
