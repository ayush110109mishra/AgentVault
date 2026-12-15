from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.v1.workspaces import get_current_user
from app.database.models import Approval, AuditLog, Event, Run, User, Workflow, WorkspaceMember
from app.database.session import get_db
from app.schemas.approval import ApprovalCreate, ApprovalOut

router = APIRouter()


def _require_workspace_membership(
    db: Session,
    workflow: Workflow,
    current_user: User,
    require_owner: bool = False,
) -> None:
    """Ensure current_user belongs to the workflow's workspace (and optionally is owner)."""
    if workflow.workspace_id is None:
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
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this workspace's workflows",
        )
    if require_owner and membership.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace owners can approve or reject workflows",
        )


@router.post(
    "/workflows/{workflow_id}/approvals",
    response_model=ApprovalOut,
    status_code=status.HTTP_201_CREATED,
)
def record_approval(
    workflow_id: int,
    payload: ApprovalCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Approval:
    """Record an approve/reject decision for a workflow awaiting approval."""
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if workflow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found",
        )

    _require_workspace_membership(db, workflow, current_user, require_owner=True)

    if not workflow.requires_approval:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workflow does not require approval",
        )

    existing_approval = (
        db.query(Approval).filter(Approval.workflow_id == workflow_id).first()
    )
    if existing_approval is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workflow already has an approval decision",
        )

    if workflow.status != "awaiting_approval":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workflow is not awaiting approval",
        )

    workflow.status = "approved" if payload.decision == "approved" else "rejected"

    approval = Approval(
        workflow_id=workflow_id,
        decision=payload.decision,
        decided_by=current_user.id,
        reason=payload.reason,
    )
    db.add(approval)

    existing_runs = db.query(Run).filter(Run.workflow_id == workflow_id).all()
    for run in existing_runs:
        db.add(
            Event(
                run_id=run.id,
                event_type=payload.decision,
                detail=payload.reason,
            )
        )

    request_id = getattr(request.state, "request_id", None) or str(uuid4())
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="workflow.approve" if payload.decision == "approved" else "workflow.reject",
            resource_type="workflow",
            resource_id=str(workflow_id),
            request_id=request_id,
            detail=payload.reason,
        )
    )

    db.commit()
    db.refresh(approval)
    return approval


@router.get("/workflows/{workflow_id}/approvals", response_model=list[ApprovalOut])
def list_workflow_approvals(
    workflow_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Approval]:
    """List all approval records for a workflow."""
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if workflow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found",
        )

    _require_workspace_membership(db, workflow, current_user, require_owner=True)

    return (
        db.query(Approval)
        .filter(Approval.workflow_id == workflow_id)
        .order_by(Approval.id.asc())
        .all()
    )


@router.get("/approvals/{approval_id}", response_model=ApprovalOut)
def get_approval(
    approval_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Approval:
    """Retrieve a single approval record by ID."""
    approval = db.query(Approval).filter(Approval.id == approval_id).first()
    if approval is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval not found",
        )

    workflow = db.query(Workflow).filter(Workflow.id == approval.workflow_id).first()
    if workflow is not None:
        _require_workspace_membership(db, workflow, current_user, require_owner=True)

    return approval
