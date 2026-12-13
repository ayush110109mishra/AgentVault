from datetime import datetime
from pydantic import BaseModel, ConfigDict


class AgentOut(BaseModel):
    """Registered agent response schema matching agent-registry.ts fields."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: str
    name: str
    role: str
    risk_profile: str
    created_at: datetime
