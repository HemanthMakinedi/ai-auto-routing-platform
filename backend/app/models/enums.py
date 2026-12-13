"""Controlled domain enums for model tiers, classification, routing, evaluation, and fallbacks."""

from enum import Enum


class ModelTier(str, Enum):
    """Target capability and cost tier for routed models."""

    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class ModelStatus(str, Enum):
    """Operational availability status in the Model Registry."""

    ENABLED = "enabled"
    DISABLED = "disabled"


class LatencyClass(str, Enum):
    """Expected inference latency profile."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ComplexityTier(str, Enum):
    """Controlled query complexity classification output."""

    SIMPLE = "simple"
    MEDIUM = "medium"
    COMPLEX = "complex"


class RouterStrategy(str, Enum):
    """Available routing engine implementations."""

    RULE_BASED = "rule_based"
    SCORING = "scoring"
    HYBRID = "hybrid"


class RoutingStatus(str, Enum):
    """Controlled execution lifecycle states for a routed request."""

    CREATED = "created"
    CLASSIFIED = "classified"
    ROUTED = "routed"
    EXECUTED = "executed"
    FAILED = "failed"
    FALLBACK_TRIGGERED = "fallback_triggered"
    COMPLETED = "completed"


TERMINAL_ROUTING_STATUSES = frozenset(
    {RoutingStatus.COMPLETED.value}
)


class RoutingEvaluationResult(str, Enum):
    """Evaluation classification comparing expected_tier vs selected_tier."""

    CORRECT = "correct"
    ACCEPTABLE = "acceptable"
    INCORRECT = "incorrect"


class FallbackTrigger(str, Enum):
    """Failure modes handled by the Fallback Engine."""

    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    PROVIDER_ERROR = "provider_error"


class FallbackAction(str, Enum):
    """Recovery actions taken by the Fallback Engine."""

    RETRY = "retry"
    ESCALATE_TIER = "escalate_tier"
    ALTERNATIVE_MODEL = "alternative_model"


class FallbackOutcome(str, Enum):
    """Classified outcome of a fallback recovery attempt."""

    RECOVERED = "recovered"
    PARTIALLY_RECOVERED = "partially_recovered"
    FAILED = "failed"
