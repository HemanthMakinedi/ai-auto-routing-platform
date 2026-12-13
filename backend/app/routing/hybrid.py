"""HybridRouter combining deterministic constraint guardrails with weighted scoring."""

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
from app.routing.scoring import compute_weighted_candidate_scores


class HybridRouter(BaseRouter):
    """Applies hard safety/cost guardrails first, then ranks eligible models via scoring."""

    strategy = RouterStrategy.HYBRID

    def route(
        self,
        context: RoutingContext,
        models: list[CandidateModelSpec],
    ) -> RoutingDecision:
        eligible, rejections = partition_candidates(models, context.estimated_tokens)
        if not eligible:
            raise NoEligibleModelError("No enabled models satisfy context window requirements.")

        filtered = list(eligible)
        guardrail_notes: list[str] = []

        # Rule 1: Simple high-confidence queries should not overroute to Large if cheaper tiers exist
        if (
            context.complexity_score < 0.35
            and context.confidence_score >= context.confidence_threshold
        ):
            non_large = [m for m in filtered if m.tier != ModelTier.LARGE.value]
            if non_large:
                for m in filtered:
                    if m.tier == ModelTier.LARGE.value:
                        rejections[f"{m.provider}/{m.model_name}"] = (
                            "Hybrid guardrail: prevented overrouting Simple query to large tier."
                        )
                filtered = non_large
                guardrail_notes.append("prevented Simple->large overrouting")

        # Rule 2: Complex queries (>=0.70) route to Large tier when available to prevent underrouting
        if context.complexity_score >= 0.70:
            large_only = [m for m in filtered if m.tier == ModelTier.LARGE.value]
            if large_only:
                for m in filtered:
                    if m.tier != ModelTier.LARGE.value:
                        rejections[f"{m.provider}/{m.model_name}"] = (
                            f"Hybrid guardrail: prevented underrouting Complex query to {m.tier} tier."
                        )
                filtered = large_only
                guardrail_notes.append("enforced large tier for Complex query")

        # Rule 3: Low-confidence Simple classifications guard against Small-only risk
        if (
            context.complexity_score < 0.35
            and context.confidence_score < context.confidence_threshold
        ):
            non_small = [m for m in filtered if m.tier != ModelTier.SMALL.value]
            if non_small:
                for m in filtered:
                    if m.tier == ModelTier.SMALL.value:
                        rejections[f"{m.provider}/{m.model_name}"] = (
                            f"Hybrid guardrail: confidence {context.confidence_score:.2f} < "
                            f"{context.confidence_threshold:.2f}, avoided small tier."
                        )
                filtered = non_small
                guardrail_notes.append("low-confidence safety bump")

        winner, candidate_scores, tier_scores = compute_weighted_candidate_scores(
            context, filtered
        )
        winner_key = f"{winner.provider}/{winner.model_name}"
        winner_score = candidate_scores[winner_key]

        for m in filtered:
            key = f"{m.provider}/{m.model_name}"
            if key != winner_key:
                rejections[key] = (
                    f"Hybrid weighted score {candidate_scores[key]:.4f} < selected {winner_score:.4f}."
                )

        guard_str = ", ".join(guardrail_notes) if guardrail_notes else "no tier exclusions triggered"
        reason = (
            f"HybridRouter ({guard_str}) selected {winner.model_name} ({winner.tier}) "
            f"with score {winner_score:.4f}."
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
