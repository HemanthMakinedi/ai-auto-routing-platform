"""Routing Evaluation Engine evaluating selected_tier vs expected_tier, overrouting, and underrouting."""

from dataclasses import dataclass

from app.models.enums import ModelTier, RoutingEvaluationResult

_TIER_RANK: dict[str, int] = {
    ModelTier.SMALL.value: 0,
    ModelTier.MEDIUM.value: 1,
    ModelTier.LARGE.value: 2,
}


@dataclass(frozen=True)
class RoutingEvaluationOutcome:
    """Normalized routing evaluation result with quality score and drift flags."""

    expected_tier: str
    selected_tier: str
    result: RoutingEvaluationResult
    quality_score: float
    is_overrouting: bool
    is_underrouting: bool
    confidence_score: float
    explanation: str


class RoutingEvaluationEngine:
    """Evaluates routing tier selections against expected optimal tiers."""

    def evaluate(
        self,
        *,
        expected_tier: str,
        selected_tier: str,
        confidence_score: float = 1.0,
    ) -> RoutingEvaluationOutcome:
        """Classify routing accuracy (correct/acceptable/incorrect) and quality_score (0.0-1.0)."""
        exp = expected_tier.lower()
        sel = selected_tier.lower()
        exp_rank = _TIER_RANK[exp]
        sel_rank = _TIER_RANK[sel]
        diff = sel_rank - exp_rank

        if diff == 0:
            result = RoutingEvaluationResult.CORRECT
            quality_score = 1.0
            is_over = False
            is_under = False
            explanation = f"Exact tier match: expected '{exp}' and selected '{sel}'."
        elif diff == 1:
            result = RoutingEvaluationResult.ACCEPTABLE
            quality_score = 0.78
            is_over = False
            is_under = False
            explanation = (
                f"Acceptable 1-tier upward buffer: expected '{exp}', selected '{sel}'."
            )
        elif diff >= 2:
            result = RoutingEvaluationResult.INCORRECT
            quality_score = 0.35
            is_over = True
            is_under = False
            explanation = (
                f"Incorrect (Overrouting): '{exp}' task routed to expensive '{sel}' tier."
            )
        else:
            result = RoutingEvaluationResult.INCORRECT
            quality_score = 0.20 if diff == -1 else 0.0
            is_over = False
            is_under = True
            explanation = (
                f"Incorrect (Underrouting): '{exp}' task routed to weaker '{sel}' tier."
            )

        return RoutingEvaluationOutcome(
            expected_tier=exp,
            selected_tier=sel,
            result=result,
            quality_score=quality_score,
            is_overrouting=is_over,
            is_underrouting=is_under,
            confidence_score=round(max(0.0, min(1.0, confidence_score)), 4),
            explanation=explanation,
        )
