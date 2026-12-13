"""Weighted Complexity Classification Engine producing score, tier, confidence, and explanation."""

from dataclasses import dataclass

from app.classification.features import ExtractedFeatures, FeatureExtractor
from app.models.enums import ComplexityTier


@dataclass(frozen=True)
class ClassificationResult:
    """Structured output of ComplexityClassifier."""

    complexity_score: float
    tier: ComplexityTier
    confidence_score: float
    explanation: str
    features: ExtractedFeatures
    feature_contributions: dict[str, float]

    def to_artifact_dict(self) -> dict:
        """Serialize complete classifier snapshot for `routing_artifacts.classifier_output`."""
        return {
            "tier": self.tier.value,
            "complexity_score": self.complexity_score,
            "confidence_score": self.confidence_score,
            "explanation": self.explanation,
            "features": self.features.to_dict(),
            "feature_contributions": self.feature_contributions,
        }


class ComplexityClassifier:
    """Analyzes query features across length, reasoning, constraints, and output complexity."""

    def __init__(
        self,
        *,
        extractor: FeatureExtractor | None = None,
        simple_cutoff: float = 0.35,
        complex_cutoff: float = 0.70,
    ) -> None:
        self._extractor = extractor or FeatureExtractor()
        self._simple_cutoff = simple_cutoff
        self._complex_cutoff = complex_cutoff

    def classify(self, query: str) -> ClassificationResult:
        """Classify query into simple/medium/complex with score, contributions, and explanation."""
        feat = self._extractor.extract(query)

        # 1. Query Length Contribution (0.00 - 0.16)
        length_norm = min(1.0, feat.word_count / 45.0)
        length_contrib = round(length_norm * 0.16, 4)

        # 2. Reasoning Demand Contribution (0.00 - 0.44)
        complex_signal = min(1.0, len(feat.complex_reasoning_cues) * 0.50)
        moderate_signal = min(0.65, len(feat.moderate_reasoning_cues) * 0.36)
        reasoning_signal = max(complex_signal, moderate_signal)
        reasoning_contrib = round(reasoning_signal * 0.44, 4)

        # 3. Context & Constraints Contribution (0.00 - 0.22)
        constraint_count = (
            len(feat.context_cues)
            + len(feat.constraint_cues)
            + feat.numbered_steps_count
            + max(0, feat.clause_count - 2)
        )
        constraint_signal = min(1.0, constraint_count * 0.28)
        constraint_contrib = round(constraint_signal * 0.22, 4)

        # 4. Output Complexity Contribution (0.00 - 0.22)
        if feat.code_arch_cues:
            output_signal = min(1.0, 0.75 + 0.15 * len(feat.code_arch_cues))
        elif feat.structured_output_cues:
            output_signal = min(0.75, 0.55 + 0.10 * len(feat.structured_output_cues))
        else:
            output_signal = 0.0
        output_contrib = round(output_signal * 0.22, 4)

        # 5. Synergy bonus for multi-factor architecture / complex reasoning prompts
        synergy = 0.0
        if len(feat.complex_reasoning_cues) >= 2 or (
            feat.complex_reasoning_cues and (feat.code_arch_cues or constraint_count >= 2)
        ):
            synergy = 0.18 if len(feat.complex_reasoning_cues) >= 2 else 0.14

        # 6. Simple-cue dampening when clear lookup/translation pattern has zero complex markers
        simple_adjustment = 0.0
        if (
            (feat.simple_cues or feat.is_arithmetic_lookup)
            and not feat.complex_reasoning_cues
            and not feat.code_arch_cues
            and len(feat.constraint_cues) == 0
        ):
            simple_adjustment = -0.10

        base_floor = 0.08 if feat.word_count <= 5 else 0.12
        raw_score = (
            base_floor
            + length_contrib
            + reasoning_contrib
            + constraint_contrib
            + output_contrib
            + synergy
            + simple_adjustment
        )
        complexity_score = round(max(0.05, min(0.99, raw_score)), 4)

        if complexity_score >= self._complex_cutoff:
            tier = ComplexityTier.COMPLEX
            boundary_dist = complexity_score - self._complex_cutoff
        elif complexity_score >= self._simple_cutoff:
            tier = ComplexityTier.MEDIUM
            boundary_dist = min(
                complexity_score - self._simple_cutoff,
                self._complex_cutoff - complexity_score,
            )
        else:
            tier = ComplexityTier.SIMPLE
            boundary_dist = self._simple_cutoff - complexity_score

        confidence_score = round(min(0.98, 0.62 + (boundary_dist * 1.15)), 4)

        contributions = {
            "base_floor": round(base_floor, 4),
            "length_contribution": length_contrib,
            "reasoning_contribution": reasoning_contrib,
            "context_constraint_contribution": constraint_contrib,
            "output_complexity_contribution": output_contrib,
            "synergy_adjustment": round(synergy, 4),
            "simple_cue_adjustment": round(simple_adjustment, 4),
        }

        explanation = self._build_explanation(
            tier=tier,
            score=complexity_score,
            confidence=confidence_score,
            feat=feat,
        )

        return ClassificationResult(
            complexity_score=complexity_score,
            tier=tier,
            confidence_score=confidence_score,
            explanation=explanation,
            features=feat,
            feature_contributions=contributions,
        )

    @staticmethod
    def _build_explanation(
        *,
        tier: ComplexityTier,
        score: float,
        confidence: float,
        feat: ExtractedFeatures,
    ) -> str:
        factors: list[str] = [
            f"{feat.word_count} words (~{feat.estimated_tokens} tokens)"
        ]
        if feat.complex_reasoning_cues:
            factors.append(
                f"high reasoning demand cues ({', '.join(feat.complex_reasoning_cues[:4])})"
            )
        elif feat.moderate_reasoning_cues:
            factors.append(
                f"moderate reasoning cues ({', '.join(feat.moderate_reasoning_cues[:4])})"
            )
        if feat.context_cues or feat.constraint_cues:
            combined = feat.context_cues + feat.constraint_cues
            factors.append(f"context/constraint requirements ({', '.join(combined[:4])})")
        if feat.output_complexity_label != "plain_text":
            factors.append(f"output format={feat.output_complexity_label}")
        if feat.simple_cues or feat.is_arithmetic_lookup:
            cues = feat.simple_cues or ["arithmetic_lookup"]
            factors.append(f"simple intent cues ({', '.join(cues[:3])})")

        return (
            f"Classified as '{tier.value}' (score={score:.2f}, confidence={confidence:.2f}) "
            f"driven by: {'; '.join(factors)}."
        )
