"""Health and readiness response schemas."""

from typing import Dict, List, Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness probe response."""

    status: str
    service: str
    version: str


class ReadinessResponse(BaseModel):
    """Readiness probe response verifying DB, routing_configs, and enabled models."""

    status: str
    database: str
    routing_config_active: bool
    enabled_models_count: int
    tiers_available: List[str]
    tier_counts: Dict[str, int]
    reason: Optional[str] = None
