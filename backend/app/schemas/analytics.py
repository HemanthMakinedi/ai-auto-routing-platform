"""Pydantic schemas for Routing, Cost Optimization, Performance, and Snapshot analytics."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class DailyTrendPoint(BaseModel):
    """Daily routing volume, savings, and latency trend bucket."""

    date: str
    requests: int
    actual_cost: float
    potential_cost: float
    cost_savings: float
    avg_latency_ms: float


class OverviewAnalyticsResponse(BaseModel):
    """Executive overview metrics aggregating routing, cost, and latency."""

    total_requests: int
    completed_requests: int
    failed_requests: int
    routing_accuracy_percent: float
    acceptable_rate_percent: float
    incorrect_rate_percent: float
    overrouting_rate_percent: float
    underrouting_rate_percent: float
    avg_quality_score: Optional[float] = None
    actual_cost: float
    potential_cost: float
    cost_savings: float
    cost_lost: float
    cost_efficiency_percent: float
    avg_latency_ms: float
    fallback_rate_percent: float
    requests_by_tier: Dict[str, int]
    requests_by_model: Dict[str, int]
    requests_by_strategy: Dict[str, int]
    daily_trends: List[DailyTrendPoint]


class CostAnalyticsResponse(BaseModel):
    """Separated Cost Optimization Analytics (`actual_cost`, `potential_cost`, `cost_savings`, `cost_lost`)."""

    total_requests: int
    actual_cost: float
    potential_cost: float
    cost_savings: float
    cost_lost: float
    cost_efficiency_percent: float
    cost_if_small_total: float
    cost_if_medium_total: float
    cost_if_large_total: float
    cost_per_tier: Dict[str, float]
    savings_by_tier: Dict[str, float]
    savings_by_strategy: Dict[str, float]
    savings_by_model: Dict[str, float]
    cost_trends: List[DailyTrendPoint]


class PerformanceAnalyticsResponse(BaseModel):
    """Latency percentiles (P50/P95/P99) and reliability rates computed from live records."""

    total_requests: int
    average_latency_ms: float
    min_latency_ms: float
    max_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    fallback_rate_percent: float
    timeout_rate_percent: float
    provider_error_rate_percent: float
    latency_by_tier: Dict[str, float]
    latency_by_model: Dict[str, float]


class RoutingQualityAnalyticsResponse(BaseModel):
    """Routing quality, overrouting/underrouting rates, quality scores, and confusion matrix."""

    total_evaluations: int
    correct_count: int
    acceptable_count: int
    incorrect_count: int
    routing_accuracy_percent: float
    acceptable_routing_rate_percent: float
    incorrect_routing_rate_percent: float
    overrouting_count: int
    overrouting_rate_percent: float
    underrouting_count: int
    underrouting_rate_percent: float
    avg_quality_score: Optional[float] = None
    tier_matrix: Dict[str, Dict[str, int]]


class AnalyticsSnapshotCreateRequest(BaseModel):
    """Request to compute and persist a point-in-time analytics snapshot."""

    snapshot_type: Literal["routing", "cost", "performance"]
    scope_key: str = Field(default="global", min_length=1, max_length=128)


class AnalyticsSnapshotResponse(BaseModel):
    """Serialized persisted analytics snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    snapshot_id: str
    snapshot_type: str
    scope_key: str
    payload: Dict[str, Any]
    computed_at: datetime
    created_at: datetime
