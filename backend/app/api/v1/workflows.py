from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.models import Workflow
from app.database.session import get_db
from app.schemas.workflow import WorkflowCreate, WorkflowOut

router = APIRouter()


@router.post("", response_model=WorkflowOut, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreate,
    db: Session = Depends(get_db),
) -> Workflow:
    """Submit a workflow goal and store it with status='pending'."""
    goal_text = payload.goal.strip()
    if not goal_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Goal is required.",
        )

    initial_status = "awaiting_approval" if payload.requires_approval else "pending"
    workflow = Workflow(
        workspace_id=payload.workspace_id,
        goal=goal_text,
        task_type="general",
        status=initial_status,
        requires_approval=payload.requires_approval,
    )
    db.add(workflow)
    db.commit()
    db.refresh(workflow)
    return workflow


@router.get("/{workflow_id}", response_model=WorkflowOut)
def get_workflow(
    workflow_id: int,
    db: Session = Depends(get_db),
) -> Workflow:
    """Retrieve a stored workflow by ID."""
    workflow = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if workflow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found",
        )
    return workflow
