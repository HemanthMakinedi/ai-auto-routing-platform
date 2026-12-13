"""Shadow Routing Engine computing non-blocking shadow router comparisons and deltas."""

from dataclasses import dataclass
from typing import Any

from app.routing.base import CandidateModelSpec, RoutingContext, RoutingDecision
from app.routing.registry import RouterRegistry


@dataclass(frozen=True)
class ShadowComparisonOutcome:
    """Persisted diff between actual primary router and shadow router."""

    actual_router: str
    shadow_router: str
    actual_decision: dict[str, Any]
    shadow_decision: dict[str, Any]
    agreement: bool
    tier_difference: bool
    model_difference: bool
    cost_delta: float
    latency_delta: float


class ShadowRoutingEngine:
    """Evaluates a shadow router alongside the primary router without impacting user response."""

    def __init__(self, router_registry: RouterRegistry | None = None) -> None:
        self._routers = router_registry or RouterRegistry()

    def evaluate_shadow(
        self,
        *,
        primary_decision: RoutingDecision,
        shadow_strategy: str,
        context: RoutingContext,
        models: list[CandidateModelSpec],
        actual_total_tokens: int,
        actual_cost: float,
        actual_latency_ms: float,
    ) -> ShadowComparisonOutcome:
        """Compute shadow decision, exact agreement, tier/model differences, and cost/latency deltas."""
        shadow_router = self._routers.get(shadow_strategy)
        shadow_decision = shadow_router.route(context, models)
        shadow_spec = next(
            m for m in models if m.model_id == shadow_decision.selected_model_id
        )

        shadow_cost = round(
            (actual_total_tokens / 1_000_000.0) * shadow_spec.cost_per_million_tokens,
            8,
        )
        shadow_latency = round(shadow_spec.estimated_latency_ms, 2)

        tier_diff = (
            primary_decision.selected_tier.value != shadow_decision.selected_tier.value
        )
        model_diff = primary_decision.selected_model != shadow_decision.selected_model
        exact_agreement = (not tier_diff) and (not model_diff)

        return ShadowComparisonOutcome(
            actual_router=primary_decision.router_name,
            shadow_router=shadow_decision.router_name,
            actual_decision={
                "tier": primary_decision.selected_tier.value,
                "model": primary_decision.selected_model,
                "cost": actual_cost,
                "latency_ms": actual_latency_ms,
                "reason": primary_decision.reason,
            },
            shadow_decision={
                "tier": shadow_decision.selected_tier.value,
                "model": shadow_decision.selected_model,
                "cost": shadow_cost,
                "latency_ms": shadow_latency,
                "reason": shadow_decision.reason,
            },
            agreement=exact_agreement,
            tier_difference=tier_diff,
            model_difference=model_diff,
            cost_delta=round(shadow_cost - actual_cost, 8),
            latency_delta=round(shadow_latency - actual_latency_ms, 2),
        )
