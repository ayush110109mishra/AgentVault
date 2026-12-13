from typing import Literal, Optional
from pydantic import BaseModel

ModelProviderType = Literal["open-weight", "ollama", "gemini", "offline-engine"]
ProviderStatusType = Literal["connected", "offline", "unconfigured", "error"]


class HealthResponse(BaseModel):
    """Schema matching the /api/health response shape from docs/day1-audit.md."""

    status: Literal["ok"] = "ok"
    activeProvider: ModelProviderType
    model: str
    isOpenWeight: bool
    providerStatus: ProviderStatusType
    license: str
    endpoint: str = "local"
    details: Optional[str] = None
    hasGeminiKey: bool
    registeredAgentsCount: int
    timestamp: int
