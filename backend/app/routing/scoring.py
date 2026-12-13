"""Weighted multi-objective ScoringRouter optimizing quality, cost, and latency."""

from app.models.enums import ModelTier, RouterStrategy
from app.routing.base import (
    TIER_CAPABILITY_LEVEL,
    BaseRouter,
    CandidateModelSpec,
    NoEligibleModelError,
    RoutingContext,
    RoutingDecision,
    partition_candidates,
    serialize_candidates,
)


def compute_weighted_candidate_scores(
    context: RoutingContext,
    candidates: list[CandidateModelSpec],
) -> tuple[CandidateModelSpec, dict[str, float], dict[str, float]]:
    """Score candidates by quality fit, normalized cost, and normalized latency."""
    max_cost = max(c.cost_per_million_tokens for c in candidates)
    min_cost = min(c.cost_per_million_tokens for c in candidates)
    cost_span = max(0.0001, max_cost - min_cost)

    max_lat = max(c.estimated_latency_ms for c in candidates)
    min_lat = min(c.estimated_latency_ms for c in candidates)
    lat_span = max(1.0, max_lat - min_lat)

    weight_sum = max(
        0.0001, context.quality_weight + context.cost_weight + context.latency_weight
    )
    qw = context.quality_weight / weight_sum
    cw = context.cost_weight / weight_sum
    lw = context.latency_weight / weight_sum

    scores: dict[str, float] = {}
    tier_best: dict[str, float] = {}
    scored_pairs: list[tuple[float, CandidateModelSpec]] = []

    for m in candidates:
        cap = TIER_CAPABILITY_LEVEL.get(m.tier, 0.5)
        deficit = max(0.0, context.complexity_score - cap)
        overkill = max(0.0, cap - context.complexity_score)
        quality_fit = max(0.0, 1.0 - (2.2 * deficit) - (0.35 * overkill))

        cost_norm = (m.cost_per_million_tokens - min_cost) / cost_span
        cost_eff = 1.0 - cost_norm if max_cost > min_cost else 1.0

        lat_norm = (m.estimated_latency_ms - min_lat) / lat_span
        lat_eff = 1.0 - lat_norm if max_lat > min_lat else 1.0

        raw_score = (qw * quality_fit) + (cw * cost_eff) + (lw * lat_eff)
        # Apply soft capability gate when complexity significantly exceeds tier capacity
        capability_gate = 1.0 if deficit <= 0.15 else max(0.15, 1.0 - (2.5 * deficit))
        total = round(raw_score * capability_gate, 4)
        key = f"{m.provider}/{m.model_name}"
        scores[key] = total
        tier_best[m.tier] = max(tier_best.get(m.tier, 0.0), total)
        scored_pairs.append((total, m))

    scored_pairs.sort(
        key=lambda item: (-item[0], item[1].cost_per_million_tokens, item[1].estimated_latency_ms)
    )
    winner = scored_pairs[0][1]
    return winner, scores, tier_best


class ScoringRouter(BaseRouter):
    """Multi-objective weighted scoring router."""

    strategy = RouterStrategy.SCORING

    def route(
        self,
        context: RoutingContext,
        models: list[CandidateModelSpec],
    ) -> RoutingDecision:
        eligible, rejections = partition_candidates(models, context.estimated_tokens)
        if not eligible:
            raise NoEligibleModelError("No enabled models satisfy context window requirements.")

        winner, candidate_scores, tier_scores = compute_weighted_candidate_scores(
            context, eligible
        )
        winner_key = f"{winner.provider}/{winner.model_name}"
        winner_score = candidate_scores[winner_key]

        for m in eligible:
            key = f"{m.provider}/{m.model_name}"
            if key != winner_key:
                rejections[key] = (
                    f"Weighted score {candidate_scores[key]:.4f} < selected {winner_score:.4f}."
                )

        reason = (
            f"ScoringRouter selected {winner.model_name} ({winner.tier}) with weighted utility "
            f"{winner_score:.4f} (weights q={context.quality_weight:.2f}, "
            f"c={context.cost_weight:.2f}, l={context.latency_weight:.2f})."
        )

        return RoutingDecision(
            request_id=context.request_id,
            selected_tier=ModelTier(winner.tier),
            selected_model=winner.model_name,
            selected_model_id=winner.model_id,
            selected_model_db_id=winner.db_id,
            complexity_score=context.complexity_score,
            confidence_score=context.confidence_score,
            reason=reason,
            router_name=self.strategy.value,
            router_scores=tier_scores,
            candidate_models=serialize_candidates(eligible),
            candidate_scores=candidate_scores,
            rejection_reasons=rejections,
        )
