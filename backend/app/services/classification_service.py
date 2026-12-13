"""Service executing standalone classification and classification benchmark suites."""

from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.classification.classifier import ComplexityClassifier
from app.models.benchmark import RoutingBenchmarkDataset
from app.models.enums import ComplexityTier
from app.schemas.classification import (
    ClassificationBenchmarkItemResult,
    ClassificationBenchmarkRequest,
    ClassificationBenchmarkResponse,
    ClassifyQueryResponse,
)


class ClassificationDatasetNotFoundError(Exception):
    """Raised when a referenced classification benchmark dataset is missing."""


class ClassificationEmptyBenchmarkError(Exception):
    """Raised when neither a non-empty dataset nor inline cases are provided."""


class ClassificationService:
    """Provides standalone query classification and labeled accuracy benchmarks."""

    def __init__(self, classifier: Optional[ComplexityClassifier] = None) -> None:
        self._classifier = classifier or ComplexityClassifier()

    def classify_query(self, query: str) -> ClassifyQueryResponse:
        """Analyze query complexity and return scores, features, contributions, and explanation."""
        res = self._classifier.classify(query)
        return ClassifyQueryResponse(
            complexity_score=res.complexity_score,
            tier=res.tier,
            confidence_score=res.confidence_score,
            explanation=res.explanation,
            features=res.features.to_dict(),
            feature_contributions=res.feature_contributions,
        )

    async def run_benchmark(
        self,
        session: AsyncSession,
        payload: ClassificationBenchmarkRequest,
    ) -> ClassificationBenchmarkResponse:
        """Evaluate ComplexityClassifier accuracy against a stored dataset or inline cases."""
        ds_id: Optional[str] = None
        ds_name: Optional[str] = None
        ds_version: Optional[str] = None
        pairs: list[tuple[str, str]] = []

        if payload.dataset_id:
            ds = await session.scalar(
                select(RoutingBenchmarkDataset)
                .options(selectinload(RoutingBenchmarkDataset.items))
                .where(RoutingBenchmarkDataset.dataset_id == payload.dataset_id)
            )
            if ds is None:
                raise ClassificationDatasetNotFoundError(
                    f"Benchmark dataset '{payload.dataset_id}' not found."
                )
            ds_id = ds.dataset_id
            ds_name = ds.dataset_name
            ds_version = ds.dataset_version
            pairs = [(item.query, item.expected_complexity) for item in ds.items]
        else:
            pairs = [(c.query, c.expected_complexity.value) for c in payload.cases]

        if not pairs:
            raise ClassificationEmptyBenchmarkError(
                "Benchmark requires a non-empty dataset_id or inline cases."
            )

        tiers = [t.value for t in ComplexityTier]
        confusion: dict[str, dict[str, int]] = {
            exp: {pred: 0 for pred in tiers} for exp in tiers
        }
        tier_totals = {t: 0 for t in tiers}
        tier_correct = {t: 0 for t in tiers}

        item_results: list[ClassificationBenchmarkItemResult] = []
        confidences: list[float] = []
        correct_count = 0

        for query, expected_raw in pairs:
            exp_norm = expected_raw.lower()
            res = self._classifier.classify(query)
            pred = res.tier.value
            is_ok = pred == exp_norm
            if is_ok:
                correct_count += 1
                tier_correct[exp_norm] = tier_correct.get(exp_norm, 0) + 1
            tier_totals[exp_norm] = tier_totals.get(exp_norm, 0) + 1
            confusion.setdefault(exp_norm, {t: 0 for t in tiers})
            confusion[exp_norm][pred] = confusion[exp_norm].get(pred, 0) + 1
            confidences.append(res.confidence_score)

            item_results.append(
                ClassificationBenchmarkItemResult(
                    query=query,
                    expected_complexity=ComplexityTier(exp_norm),
                    predicted_complexity=res.tier,
                    complexity_score=res.complexity_score,
                    confidence_score=res.confidence_score,
                    is_correct=is_ok,
                    explanation=res.explanation,
                )
            )

        per_tier = {
            t: round((tier_correct[t] / tier_totals[t]) * 100.0, 2)
            if tier_totals[t] > 0
            else 0.0
            for t in tiers
        }
        total = len(pairs)

        return ClassificationBenchmarkResponse(
            dataset_id=ds_id,
            dataset_name=ds_name,
            dataset_version=ds_version,
            total_items=total,
            correct_count=correct_count,
            accuracy_percent=round((correct_count / total) * 100.0, 2),
            avg_confidence=round(sum(confidences) / len(confidences), 4),
            per_tier_accuracy=per_tier,
            confusion_matrix=confusion,
            results=item_results,
        )
