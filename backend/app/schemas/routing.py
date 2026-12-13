"""Pydantic schemas for Routing requests, decisions, artifacts, and replay trace responses."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ComplexityTier, ModelTier, RouterStrategy, RoutingStatus
from app.schemas.evaluation import RoutingEvaluationItem
from app.schemas.phase6 import FallbackEventResponse, ShadowDecisionResponse


class RouteQueryRequest(BaseModel):
    """Payload submitting a user query to the AI Auto-Routing Engine."""

    query: str = Field(..., min_length=1)
    router_strategy: Optional[RouterStrategy] = None
    cost_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    latency_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    quality_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    expected_tier: Optional[ModelTier] = None
    shadow_router: Optional[RouterStrategy] = None
    enable_shadow: bool = True
    enable_fallback: bool = True
    simulate_fault: Optional[Literal["timeout", "rate_limit", "provider_error", "slow_response"]] = None
    simulate_fallback_fault: Optional[Literal["timeout", "rate_limit", "provider_error"]] = None


class RoutingDecisionResponse(BaseModel):
    """Serialized RoutingDecisionRecord."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    decision_id: str
    router_name: str
    selected_tier: str
    selected_model: str
    decision_reason: str
    confidence: float
    created_at: datetime


class RoutingArtifactResponse(BaseModel):
    """Serialized RoutingArtifact containing candidates, scores, and rejection reasons."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    artifact_id: str
    classifier_output: Dict[str, Any]
    router_scores: Dict[str, Any]
    candidate_models: List[Dict[str, Any]]
    candidate_scores: Optional[Dict[str, Any]] = None
    rejection_reasons: Optional[Dict[str, Any]] = None
    debug_data: Optional[Dict[str, Any]] = None
    created_at: datetime


class RoutingRequestSummaryResponse(BaseModel):
    """Summary view of a routed query request."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: str
    query: str
    complexity_score: float
    classification: ComplexityTier
    confidence: float
    router_strategy: RouterStrategy
    selected_tier: ModelTier
    selected_model: str
    latency: float
    cost: float
    cost_savings: float
    fallback_used: bool
    status: RoutingStatus
    created_at: datetime


class RoutingRequestDetailResponse(RoutingRequestSummaryResponse):
    """Complete routed request inspection with cost comparisons, decisions, and artifacts."""

    feature_values: Optional[Dict[str, Any]] = None
    classification_reason: str
    input_tokens: int
    output_tokens: int
    cost_if_small: float
    cost_if_medium: float
    cost_if_large: float
    cost_lost: float
    cost_efficiency: float
    response_text: Optional[str] = None
    trace_steps: Optional[List[Dict[str, Any]]] = None
    decisions: List[RoutingDecisionResponse] = []
    evaluations: List[RoutingEvaluationItem] = []
    shadow_decisions: List[ShadowDecisionResponse] = []
    fallback_events: List[FallbackEventResponse] = []
    artifacts: List[RoutingArtifactResponse] = []


class PaginatedRoutingRequestsResponse(BaseModel):
    """Paginated list of routed requests."""

    items: List[RoutingRequestSummaryResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
