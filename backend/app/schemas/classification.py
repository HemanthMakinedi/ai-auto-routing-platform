"""Pydantic schemas for standalone Complexity Classification and Classification Benchmarks."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.enums import ComplexityTier


class ClassifyQueryRequest(BaseModel):
    """Query submitted for standalone complexity classification."""

    query: str = Field(..., min_length=1)


class ClassifyQueryResponse(BaseModel):
    """Detailed complexity analysis with feature snapshots and contribution scores."""

    complexity_score: float
    tier: ComplexityTier
    confidence_score: float
    explanation: str
    features: Dict[str, Any]
    feature_contributions: Dict[str, float]


class ClassificationBenchmarkCase(BaseModel):
    """Optional ad-hoc test case for classification benchmarking."""

    query: str = Field(..., min_length=1)
    expected_complexity: ComplexityTier


class ClassificationBenchmarkRequest(BaseModel):
    """Run complexity classification benchmark against a dataset_id or inline cases."""

    dataset_id: Optional[str] = Field(default=None, max_length=64)
    cases: List[ClassificationBenchmarkCase] = Field(default_factory=list)


class ClassificationBenchmarkItemResult(BaseModel):
    """Single item classification comparison."""

    query: str
    expected_complexity: ComplexityTier
    predicted_complexity: ComplexityTier
    complexity_score: float
    confidence_score: float
    is_correct: bool
    explanation: str


class ClassificationBenchmarkResponse(BaseModel):
    """Aggregate classification benchmark accuracy, per-tier breakdown, and confusion matrix."""

    dataset_id: Optional[str] = None
    dataset_name: Optional[str] = None
    dataset_version: Optional[str] = None
    total_items: int
    correct_count: int
    accuracy_percent: float
    avg_confidence: float
    per_tier_accuracy: Dict[str, float]
    confusion_matrix: Dict[str, Dict[str, int]]
    results: List[ClassificationBenchmarkItemResult]
