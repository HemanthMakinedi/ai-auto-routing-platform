"""Rule-based threshold router implementation."""

from app.models.enums import ModelTier, RouterStrategy
from app.routing.base import (
    BaseRouter,
    CandidateModelSpec,
    NoEligibleModelError,
    RoutingContext,
    RoutingDecision,
    partition_candidates,
    serialize_candidates,
)


class RuleBasedRouter(BaseRouter):
    """Threshold-based deterministic router with safety confidence escalation."""

    strategy = RouterStrategy.RULE_BASED

    def __init__(
        self,
        *,
        simple_cutoff: float = 0.35,
        complex_cutoff: float = 0.70,
    ) -> None:
        self._simple_cutoff = simple_cutoff
        self._complex_cutoff = complex_cutoff

    def route(
        self,
        context: RoutingContext,
        models: list[CandidateModelSpec],
    ) -> RoutingDecision:
        eligible, rejections = partition_candidates(models, context.estimated_tokens)
        if not eligible:
            raise NoEligibleModelError("No enabled models satisfy context window requirements.")

        if context.complexity_score >= self._complex_cutoff:
            target_tier = ModelTier.LARGE
            rule_note = (
                f"Complexity score {context.complexity_score:.2f} >= {self._complex_cutoff:.2f} threshold -> large tier"
            )
        elif context.complexity_score >= self._simple_cutoff:
            target_tier = ModelTier.MEDIUM
            rule_note = (
                f"Complexity score {context.complexity_score:.2f} in [{self._simple_cutoff:.2f}, {self._complex_cutoff:.2f}) -> medium tier"
            )
        else:
            target_tier = ModelTier.SMALL
            rule_note = (
                f"Complexity score {context.complexity_score:.2f} < {self._simple_cutoff:.2f} threshold -> small tier"
            )

        if (
            context.confidence_score < context.confidence_threshold
            and target_tier == ModelTier.SMALL
        ):
            target_tier = ModelTier.MEDIUM
            rule_note += (
                f"; escalated small->medium because confidence {context.confidence_score:.2f} "
                f"< threshold {context.confidence_threshold:.2f}"
            )

        # Resolve models matching target tier, or nearest available fallback tier
        tier_order = [ModelTier.SMALL, ModelTier.MEDIUM, ModelTier.LARGE]
        preferred_order = [target_tier] + [
            t for t in tier_order if t != target_tier
        ]
        if target_tier == ModelTier.LARGE:
            preferred_order = [ModelTier.LARGE, ModelTier.MEDIUM, ModelTier.SMALL]
        elif target_tier == ModelTier.MEDIUM:
            preferred_order = [ModelTier.MEDIUM, ModelTier.LARGE, ModelTier.SMALL]

        chosen: CandidateModelSpec | None = None
        for t in preferred_order:
            in_tier = sorted(
                [m for m in eligible if m.tier == t.value],
                key=lambda m: (m.cost_per_million_tokens, m.estimated_latency_ms),
            )
            if in_tier:
                chosen = in_tier[0]
                if t != target_tier:
                    rule_note += f" (no enabled model in {target_tier.value}; selected nearest tier {t.value})"
                break

        assert chosen is not None
        candidate_scores: dict[str, float] = {}
        for m in eligible:
            key = f"{m.provider}/{m.model_name}"
            is_target = m.tier == chosen.tier
            score = 1.0 if m.model_id == chosen.model_id else (0.75 if is_target else 0.25)
            candidate_scores[key] = score
            if m.model_id != chosen.model_id:
                rejections[key] = (
                    "Higher cost/latency peer in target tier."
                    if is_target
                    else f"Tier '{m.tier}' excluded by threshold rule (selected '{chosen.tier}')."
                )

        router_scores = {
            ModelTier.SMALL.value: 1.0 if chosen.tier == ModelTier.SMALL.value else 0.25,
            ModelTier.MEDIUM.value: 1.0 if chosen.tier == ModelTier.MEDIUM.value else 0.25,
            ModelTier.LARGE.value: 1.0 if chosen.tier == ModelTier.LARGE.value else 0.25,
        }

        return RoutingDecision(
            request_id=context.request_id,
            selected_tier=ModelTier(chosen.tier),
            selected_model=chosen.model_name,
            selected_model_id=chosen.model_id,
            selected_model_db_id=chosen.db_id,
            complexity_score=context.complexity_score,
            confidence_score=context.confidence_score,
            reason=rule_note,
            router_name=self.strategy.value,
            router_scores=router_scores,
            candidate_models=serialize_candidates(eligible),
            candidate_scores=candidate_scores,
            rejection_reasons=rejections,
        )
