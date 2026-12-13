from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict


class ApprovalCreate(BaseModel):
    """Payload for recording an approval or rejection decision."""

    decision: Literal["approved", "rejected"]
    reason: Optional[str] = None


class ApprovalOut(BaseModel):
    """Approval decision response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workflow_id: int
    decision: Literal["approved", "rejected"]
    decided_by: int
    reason: Optional[str] = None
    decided_at: datetime
