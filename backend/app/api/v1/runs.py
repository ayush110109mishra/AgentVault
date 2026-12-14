from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database.models import Run, Workflow
from app.database.session import get_db
from app.schemas.run import RunOut

router = APIRouter()


@router.post(
    "/workflows/{workflow_id}/runs",
    response_model=RunOut,
    status_code=status.HTTP_201_CREATED,
)
def create_run(workflow_id: int, db: Session = Depends(get_db)) -> Run:
    """Create a new queued Run record for a workflow."""
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if workflow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found",
        )
    if workflow.status == "awaiting_approval":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workflow requires approval before a run can be created",
        )
    if workflow.status not in ("pending", "approved"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot create run for workflow in status '{workflow.status}'",
        )

    run = Run(workflow_id=workflow_id, status="queued")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, db: Session = Depends(get_db)) -> Run:
    """Retrieve a single Run by ID."""
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )
    return run


@router.get("/workflows/{workflow_id}/runs", response_model=list[RunOut])
def list_workflow_runs(
    workflow_id: int, db: Session = Depends(get_db)
) -> list[Run]:
    """List all Run records for a given workflow."""
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if workflow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found",
        )

    return (
        db.query(Run)
        .filter(Run.workflow_id == workflow_id)
        .order_by(Run.id.asc())
        .all()
    )


@router.post("/runs/{run_id}/execute", response_model=RunOut)
async def execute_run(
    run_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> Run:
    """Dispatch a queued Run to the ARQ Redis worker queue."""
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )

    workflow = db.query(Workflow).filter(Workflow.id == run.workflow_id).first()
    if (
        workflow is not None
        and workflow.requires_approval
        and workflow.status != "approved"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot execute: workflow requires approval and has not been approved",
        )

    if run.status != "queued":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Run cannot be executed from status '{run.status}'",
        )

    arq_pool = getattr(request.app.state, "arq_pool", None)
    if arq_pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis queue is unavailable",
        )

    await arq_pool.enqueue_job("execute_run_task", run.id)
    run.status = "running"
    run.started_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)
    return run
