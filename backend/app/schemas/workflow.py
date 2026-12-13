from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class WorkflowCreate(BaseModel):
    """Payload for submitting a new workflow goal."""

    goal: str = Field(..., min_length=1)
    context: Optional[Any] = None
    workspace_id: Optional[int] = None
    requires_approval: bool = False


class WorkflowOut(BaseModel):
    """Workflow response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: Optional[int] = None
    goal: str
    task_type: str
    status: str
    requires_approval: bool
    created_at: datetime
