"""Service registry data models."""

from pydantic import BaseModel, Field


class ServiceEntry(BaseModel):
    service_id: str
    kind: str = ""
    base_url: str = ""
    ws_url: str | None = None
    health_path: str = "/health"
    capabilities: list[str] = Field(default_factory=list)
    registered_at: float = 0.0
    last_heartbeat: float = 0.0
    metadata: dict = Field(default_factory=dict)
