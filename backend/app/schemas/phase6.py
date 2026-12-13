"""Pydantic schemas for Shadow Routing, Fallback Events, Datasets, Experiments, and Offline Simulator."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ComplexityTier,
    FallbackAction,
    FallbackOutcome,
    FallbackTrigger,
    ModelTier,
    RouterStrategy,
)


class ShadowDecisionResponse(BaseModel):
    """Serialized ShadowDecision comparing primary vs shadow routing."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    shadow_id: str
    request_id_str: Optional[str] = None
    actual_router: str
    shadow_router: str
    actual_decision: Dict[str, Any]
    shadow_decision: Dict[str, Any]
    agreement: bool
    tier_difference: bool
    model_difference: bool
    cost_delta: float
    latency_delta: float
    created_at: datetime


class PaginatedShadowResponse(BaseModel):
    """Paginated shadow decision records."""

    items: List[ShadowDecisionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ShadowAnalyticsResponse(BaseModel):
    """Shadow routing agreement, disagreement, drift, cost & latency delta summary."""

    total_comparisons: int
    exact_agreements: int
    disagreements: int
    agreement_rate_percent: float
    disagreement_rate_percent: float
    tier_difference_count: int
    tier_difference_rate_percent: float
    model_difference_count: int
    model_difference_rate_percent: float
    avg_cost_delta: float
    avg_latency_delta_ms: float


class FallbackEventResponse(BaseModel):
    """Serialized FallbackEvent."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: str
    request_id_str: Optional[str] = None
    trigger_type: FallbackTrigger
    action_taken: FallbackAction
    outcome: FallbackOutcome
    reason: str
    original_model: str
    fallback_model: str
    recovery_success: bool
    recovery_latency: float
    created_at: datetime


class FallbackAnalyticsResponse(BaseModel):
    """Aggregated fallback frequency, outcomes, and recovery latency."""

    total_events: int
    recovered_count: int
    partially_recovered_count: int
    failed_count: int
    recovery_success_rate_percent: float
    avg_recovery_latency_ms: float
    by_trigger: Dict[str, int]
    by_action: Dict[str, int]
    events: List[FallbackEventResponse]


class DatasetItemInput(BaseModel):
    """Single routing benchmark case."""

    query: str = Field(..., min_length=1)
    expected_tier: ModelTier
    expected_complexity: Optional[ComplexityTier] = None
    reason: Optional[str] = None


class DatasetItemResponse(BaseModel):
    """Serialized RoutingBenchmarkItem."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: str
    query: str
    expected_tier: ModelTier
    expected_complexity: ComplexityTier
    reason: Optional[str] = None
    created_at: datetime


class DatasetCreateRequest(BaseModel):
    """Create a versioned routing benchmark dataset."""

    dataset_name: str = Field(..., min_length=1, max_length=128)
    dataset_version: str = Field(default="1.0.0", min_length=1, max_length=64)
    description: Optional[str] = None
    items: List[DatasetItemInput] = Field(default_factory=list)
    actor: str = Field(default="api_user", max_length=128)


class DatasetUploadRequest(BaseModel):
    """Bulk JSON upload creating/auto-bumping a dataset version."""

    dataset_name: str = Field(..., min_length=1, max_length=128)
    dataset_version: Optional[str] = Field(default=None, min_length=1, max_length=64)
    description: Optional[str] = None
    cases: List[Dict[str, Any]] = Field(..., min_length=1)
    actor: str = Field(default="api_user", max_length=128)


class DatasetUpdateRequest(BaseModel):
    """Update dataset metadata/items or publish a new version."""

    description: Optional[str] = None
    dataset_version: Optional[str] = Field(default=None, min_length=1, max_length=64)
    items: Optional[List[DatasetItemInput]] = None
    actor: str = Field(default="api_user", max_length=128)


class DatasetSummaryResponse(BaseModel):
    """Dataset catalog summary."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    dataset_id: str
    dataset_name: str
    dataset_version: str
    description: Optional[str] = None
    item_count: int = 0
    created_at: datetime
    updated_at: datetime


class DatasetDetailResponse(DatasetSummaryResponse):
    """Detailed dataset view including all cases."""

    items: List[DatasetItemResponse] = []


class DatasetExportResponse(BaseModel):
    """Portable JSON export payload."""

    dataset_id: str
    dataset_name: str
    dataset_version: str
    description: Optional[str] = None
    exported_at: datetime
    items: List[DatasetItemInput]


class SimulationRunRequest(BaseModel):
    """Execute offline routing simulation across N requests (e.g. 100, 500, 1000)."""

    strategy: RouterStrategy = RouterStrategy.HYBRID
    request_count: int = Field(default=100, ge=1, le=5000)
    dataset_id: Optional[str] = Field(default=None, max_length=64)
    cost_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    latency_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    quality_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    simulated_fault_rate: float = Field(default=0.04, ge=0.0, le=1.0)


class SimulationRunResponse(BaseModel):
    """Persisted offline simulation summary compared against `always_large_model` baseline."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    simulation_id: str
    strategy: str
    request_count: int
    tier_distribution: Dict[str, Any]
    estimated_cost: float
    baseline_large_cost: float
    baseline_model_name: str
    estimated_savings: float
    estimated_latency_ms: float
    baseline_large_latency_ms: float
    estimated_latency_savings_ms: float
    estimated_quality_impact: float
    estimated_fallback_rate: float
    summary_payload: Optional[Dict[str, Any]] = None
    trace_data: Optional[Dict[str, Any]] = None
    created_at: datetime


class ExperimentCreateRequest(BaseModel):
    """Run a versioned routing experiment over a benchmark dataset."""

    experiment_name: str = Field(..., min_length=1, max_length=128)
    strategy: RouterStrategy
    version: str = Field(default="v1", min_length=1, max_length=64)
    description: Optional[str] = None
    dataset_id: Optional[str] = Field(default=None, max_length=64)
    cost_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    latency_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    quality_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    simulated_fault_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    actor: str = Field(default="api_user", max_length=128)


class ExperimentResultResponse(BaseModel):
    """Experiment execution result metrics."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    result_id: str
    total_items: int
    accuracy: float
    acceptable_rate: float
    overrouting_rate: float
    underrouting_rate: float
    avg_quality_score: float
    total_cost: float
    cost_savings: float
    avg_latency_ms: float
    latency_savings: float
    fallback_rate: float
    created_at: datetime


class ExperimentResponse(BaseModel):
    """Serialized RoutingExperiment with results."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    experiment_id: str
    experiment_name: str
    strategy: str
    version: str
    description: Optional[str] = None
    config_payload: Optional[Dict[str, Any]] = None
    created_at: datetime
    results: List[ExperimentResultResponse] = []


class ExperimentComparisonResponse(BaseModel):
    """Head-to-head comparison between Experiment A and Experiment B."""

    experiment_a: ExperimentResponse
    experiment_b: ExperimentResponse
    accuracy_delta: float
    cost_delta: float
    cost_savings_delta: float
    latency_delta: float
    latency_savings_delta: float
    quality_delta: float
    fallback_delta: float
    winner: str
