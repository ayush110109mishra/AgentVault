from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.v1.workspaces import get_current_user
from app.database.models import AuditLog, Event, Run, User, Workflow, WorkspaceMember
from app.database.session import get_db
from app.schemas.run import RunOut

router = APIRouter()


def _verify_workflow_membership(
    db: Session,
    workflow: Workflow | None,
    current_user: User,
    not_found_detail: str = "Run not found",
) -> None:
    """Return 404 if the user does not belong to the workflow's workspace."""
    if workflow is None or workflow.workspace_id is None:
        return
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
            detail=not_found_detail,
        )


@router.post(
    "/workflows/{workflow_id}/runs",
    response_model=RunOut,
    status_code=status.HTTP_201_CREATED,
)
def create_run(
    workflow_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Run:
    """Create a new queued Run record for a workflow."""
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if workflow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found",
        )
    _verify_workflow_membership(db, workflow, current_user, "Workflow not found")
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


@router.get("/runs/stale", response_model=list[RunOut])
def list_stale_runs(
    threshold_minutes: int = Query(default=10, ge=1),
    db: Session = Depends(get_db),
) -> list[Run]:
    """Internal diagnostic endpoint listing runs stuck in 'running' past threshold_minutes."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=threshold_minutes)
    return (
        db.query(Run)
        .filter(
            Run.status == "running",
            Run.started_at.isnot(None),
            Run.started_at < cutoff,
        )
        .order_by(Run.started_at.asc())
        .all()
    )


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Run:
    """Retrieve a single Run by ID."""
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )
    workflow = db.query(Workflow).filter(Workflow.id == run.workflow_id).first()
    _verify_workflow_membership(db, workflow, current_user, "Run not found")
    return run


@router.get("/workflows/{workflow_id}/runs", response_model=list[RunOut])
def list_workflow_runs(
    workflow_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Run]:
    """List all Run records for a given workflow."""
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if workflow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found",
        )
    _verify_workflow_membership(db, workflow, current_user, "Workflow not found")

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
    current_user: User = Depends(get_current_user),
) -> Run:
    """Dispatch a queued Run to the ARQ Redis worker queue."""
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )

    workflow = db.query(Workflow).filter(Workflow.id == run.workflow_id).first()
    _verify_workflow_membership(db, workflow, current_user, "Run not found")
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

    # Atomically claim the queued run before awaiting enqueue_job to prevent
    # concurrent execute calls from dispatching duplicate worker jobs.
    claimed_rows = (
        db.query(Run)
        .filter(Run.id == run.id, Run.status == "queued")
        .update(
            {"status": "running", "started_at": datetime.now(timezone.utc)},
            synchronize_session=False,
        )
    )
    db.commit()
    if claimed_rows == 0:
        db.refresh(run)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Run cannot be executed from status '{run.status}'",
        )

    try:
        await arq_pool.enqueue_job("execute_run_task", run.id)
    except Exception as exc:
        db.refresh(run)
        run.status = "dispatch_failed"
        run.result_summary = f"Queue dispatch failed: {exc}"
        db.add(
            Event(
                run_id=run.id,
                event_type="dispatch_failed",
                detail=str(exc),
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to dispatch run to worker queue",
        ) from exc

    db.refresh(run)
    db.add(
        Event(
            run_id=run.id,
            event_type="queued_for_execution",
            detail="Run dispatched to ARQ worker queue",
        )
    )
    db.commit()
    db.refresh(run)
    return run


@router.post("/runs/{run_id}/cancel", response_model=RunOut)
def cancel_run(
    run_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Run:
    """Request cooperative cancellation of a queued or running Run."""
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )
    workflow = db.query(Workflow).filter(Workflow.id == run.workflow_id).first()
    _verify_workflow_membership(db, workflow, current_user, "Run not found")
    if run.status not in ("queued", "running"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel run in status '{run.status}'",
        )

    request_id = getattr(request.state, "request_id", None) or str(uuid4())
    run.cancel_requested = True
    db.add(
        Event(
            run_id=run.id,
            event_type="cancel_requested",
            detail="Cancellation requested by user",
        )
    )
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="run.cancel",
            resource_type="run",
            resource_id=str(run.id),
            request_id=request_id,
            detail="Cancellation requested by user",
        )
    )
    db.commit()
    db.refresh(run)
    return run


@router.post("/runs/{run_id}/pause", response_model=RunOut)
def pause_run(
    run_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Run:
    """Mark a running Run as paused.

    Cooperative/best-effort pause: true mid-execution CPU/process freezing is
    not implemented; this marks pause intent and prevents the worker from
    marking the run as completed while paused.
    """
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )
    workflow = db.query(Workflow).filter(Workflow.id == run.workflow_id).first()
    _verify_workflow_membership(db, workflow, current_user, "Run not found")
    if run.status != "running":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot pause run in status '{run.status}'",
        )

    request_id = getattr(request.state, "request_id", None) or str(uuid4())
    run.status = "paused"
    db.add(
        Event(
            run_id=run.id,
            event_type="paused",
            detail="Run paused (cooperative)",
        )
    )
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="run.pause",
            resource_type="run",
            resource_id=str(run.id),
            request_id=request_id,
            detail="Run paused (cooperative)",
        )
    )
    db.commit()
    db.refresh(run)
    return run


@router.post("/runs/{run_id}/resume", response_model=RunOut)
def resume_run(
    run_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Run:
    """Resume a paused Run back to 'running'."""
    run = db.query(Run).filter(Run.id == run_id).first()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )
    workflow = db.query(Workflow).filter(Workflow.id == run.workflow_id).first()
    _verify_workflow_membership(db, workflow, current_user, "Run not found")
    if run.status != "paused":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot resume run in status '{run.status}'",
        )

    request_id = getattr(request.state, "request_id", None) or str(uuid4())
    run.status = "running"
    db.add(
        Event(
            run_id=run.id,
            event_type="resumed",
            detail="Run resumed by user",
        )
    )
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="run.resume",
            resource_type="run",
            resource_id=str(run.id),
            request_id=request_id,
            detail="Run resumed by user",
        )
    )
    db.commit()
    db.refresh(run)
    return run
