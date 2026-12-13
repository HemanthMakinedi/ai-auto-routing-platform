"""Pydantic schemas for Routing Evaluation lookups."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from app.models.enums import ModelTier, RoutingEvaluationResult


class RoutingEvaluationItem(BaseModel):
    """Serialized routing evaluation record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    evaluation_id: str
    request_id_str: Optional[str] = None
    expected_tier: ModelTier
    selected_tier: ModelTier
    result: RoutingEvaluationResult
    quality_score: float
    is_overrouting: bool
    is_underrouting: bool
    confidence_score: float
    explanation: str
    created_at: datetime


class PaginatedRoutingEvaluationsResponse(BaseModel):
    """Paginated routing evaluation list."""

    items: List[RoutingEvaluationItem]
    total: int
    page: int
    page_size: int
    total_pages: int
