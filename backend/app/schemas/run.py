from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class RunOut(BaseModel):
    """Run response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workflow_id: int
    status: str
    cancel_requested: bool = False
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result_summary: Optional[str] = None
