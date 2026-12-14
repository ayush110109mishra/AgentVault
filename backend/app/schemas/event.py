from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class EventOut(BaseModel):
    """Execution event response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    event_type: str
    detail: Optional[str] = None
    created_at: datetime
