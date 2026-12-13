"""Pluggable routing engine contracts and shared candidate filtering utilities."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from app.models.enums import ModelStatus, ModelTier, RouterStrategy

TIER_CAPABILITY_LEVEL: dict[str, float] = {
    ModelTier.SMALL.value: 0.25,
    ModelTier.MEDIUM.value: 0.60,
    ModelTier.LARGE.value: 0.95,
}

TIER_ORDER: dict[str, int] = {
    ModelTier.SMALL.value: 0,
    ModelTier.MEDIUM.value: 1,
    ModelTier.LARGE.value: 2,
}


class NoEligibleModelError(Exception):
    """Raised when zero enabled models satisfy the query requirements."""


@dataclass(frozen=True)
class CandidateModelSpec:
    """Read-only snapshot of a model from ModelsRegistry."""

    db_id: int
    model_id: str
    model_name: str
    provider: str
    tier: str
    status: str
    context_window: int
    cost_per_million_tokens: float
    latency_class: str
    estimated_latency_ms: float


@dataclass(frozen=True)
class RoutingContext:
    """Normalized query, classification, and weight inputs passed to a BaseRouter."""

    request_id: str
    query: str
    estimated_tokens: int
    complexity_score: float
    classification: str
    confidence_score: float
    classification_reason: str
    cost_weight: float = 0.35
    latency_weight: float = 0.25
    quality_weight: float = 0.40
    confidence_threshold: float = 0.65


@dataclass(frozen=True)
class RoutingDecision:
    """Normalized routing decision contract returned by every BaseRouter."""

    request_id: str
    selected_tier: ModelTier
    selected_model: str
    complexity_score: float
    confidence_score: float
    reason: str
    selected_model_id: str = ""
    selected_model_db_id: int = 0
    router_name: str = ""
    router_scores: dict[str, float] = field(default_factory=dict)
    candidate_models: list[dict[str, Any]] = field(default_factory=list)
    candidate_scores: dict[str, float] = field(default_factory=dict)
    rejection_reasons: dict[str, str] = field(default_factory=dict)


def partition_candidates(
    models: list[CandidateModelSpec],
    required_tokens: int,
) -> tuple[list[CandidateModelSpec], dict[str, str]]:
    """Filter models by enabled status and context window, recording rejection reasons."""
    eligible: list[CandidateModelSpec] = []
    rejections: dict[str, str] = {}

    for m in models:
        label = f"{m.provider}/{m.model_name}"
        if m.status != ModelStatus.ENABLED.value:
            rejections[label] = "Model status is disabled in registry."
            continue
        if m.context_window < max(1, required_tokens):
            rejections[label] = (
                f"Context window ({m.context_window}) < required tokens ({required_tokens})."
            )
            continue
        eligible.append(m)

    return eligible, rejections


def serialize_candidates(models: list[CandidateModelSpec]) -> list[dict[str, Any]]:
    """Serialize candidate specs for `routing_artifacts.candidate_models`."""
    return [
        {
            "model_id": m.model_id,
            "model_name": m.model_name,
            "provider": m.provider,
            "tier": m.tier,
            "status": m.status,
            "context_window": m.context_window,
            "cost_per_million_tokens": m.cost_per_million_tokens,
            "latency_class": m.latency_class,
            "estimated_latency_ms": m.estimated_latency_ms,
        }
        for m in models
    ]


class BaseRouter(ABC):
    """Abstract router contract producing deterministic, explainable RoutingDecisions."""

    strategy: RouterStrategy

    @abstractmethod
    def route(
        self,
        context: RoutingContext,
        models: list[CandidateModelSpec],
    ) -> RoutingDecision:
        """Select optimal tier and model for the given RoutingContext."""
