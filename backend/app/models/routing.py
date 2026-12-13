"""ORM models for routing requests, decisions, evaluations, shadow decisions, fallbacks, and artifacts."""

from typing import TYPE_CHECKING, Any, List, Optional

from sqlalchemy import (
    Boolean,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    event,
    inspect,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin
from app.models.enums import (
    TERMINAL_ROUTING_STATUSES,
    ComplexityTier,
    FallbackAction,
    FallbackOutcome,
    FallbackTrigger,
    ModelTier,
    RouterStrategy,
    RoutingEvaluationResult,
    RoutingStatus,
)

if TYPE_CHECKING:
    from app.models.model_registry import ModelsRegistry


class RoutingRequest(CreatedAtMixin, Base):
    """Tracks every routed query, complexity classification, cost optimization, and execution."""

    __tablename__ = "routing_requests"
    __table_args__ = (
        Index("ix_routing_requests_tier_created", "selected_tier", "created_at"),
        Index("ix_routing_requests_class_strategy", "classification", "router_strategy"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    feature_values: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    complexity_score: Mapped[float] = mapped_column(Float, nullable=False)
    classification: Mapped[str] = mapped_column(
        SAEnum(
            *[c.value for c in ComplexityTier],
            name="complexity_tier_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    classification_reason: Mapped[str] = mapped_column(Text, nullable=False)
    router_strategy: Mapped[str] = mapped_column(
        SAEnum(
            *[r.value for r in RouterStrategy],
            name="router_strategy_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    selected_tier: Mapped[str] = mapped_column(
        SAEnum(
            *[t.value for t in ModelTier],
            name="selected_tier_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    selected_model_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("models_registry.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    selected_model: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_if_small: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_if_medium: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_if_large: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_savings: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_lost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_efficiency: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(
        SAEnum(
            *[s.value for s in RoutingStatus],
            name="routing_status_enum",
            native_enum=False,
            validate_strings=True,
        ),
        default=RoutingStatus.CREATED.value,
        nullable=False,
        index=True,
    )
    response_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    trace_steps: Mapped[Optional[List[dict[str, Any]]]] = mapped_column(JSON, nullable=True)

    model: Mapped[Optional["ModelsRegistry"]] = relationship(back_populates="routing_requests")
    decisions: Mapped[List["RoutingDecisionRecord"]] = relationship(
        back_populates="routing_request",
        cascade="all, delete-orphan",
    )
    evaluations: Mapped[List["RoutingEvaluation"]] = relationship(
        back_populates="routing_request",
        cascade="all, delete-orphan",
    )
    shadow_decisions: Mapped[List["ShadowDecision"]] = relationship(
        back_populates="routing_request",
        cascade="all, delete-orphan",
    )
    fallback_events: Mapped[List["FallbackEvent"]] = relationship(
        back_populates="routing_request",
        cascade="all, delete-orphan",
    )
    artifacts: Mapped[List["RoutingArtifact"]] = relationship(
        back_populates="routing_request",
        cascade="all, delete-orphan",
    )


class RoutingDecisionRecord(CreatedAtMixin, Base):
    """Detailed decision log emitted by a BaseRouter implementation."""

    __tablename__ = "routing_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    decision_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("routing_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    router_name: Mapped[str] = mapped_column(String(64), nullable=False)
    selected_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    selected_model: Mapped[str] = mapped_column(String(128), nullable=False)
    decision_reason: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)

    routing_request: Mapped["RoutingRequest"] = relationship(back_populates="decisions")


class RoutingEvaluation(CreatedAtMixin, Base):
    """Quality verification of selected_tier vs expected_tier."""

    __tablename__ = "routing_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    request_id: Mapped[int] = mapped_column(
        ForeignKey("routing_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    expected_tier: Mapped[str] = mapped_column(
        SAEnum(
            *[t.value for t in ModelTier],
            name="eval_expected_tier_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
    )
    selected_tier: Mapped[str] = mapped_column(
        SAEnum(
            *[t.value for t in ModelTier],
            name="eval_selected_tier_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
    )
    result: Mapped[str] = mapped_column(
        SAEnum(
            *[v.value for v in RoutingEvaluationResult],
            name="eval_verdict_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    quality_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    is_overrouting: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_underrouting: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)

    routing_request: Mapped["RoutingRequest"] = relationship(back_populates="evaluations")


class ShadowDecision(CreatedAtMixin, Base):
    """Records primary vs shadow router agreement, differences, cost & latency deltas."""

    __tablename__ = "shadow_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shadow_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("routing_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actual_router: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    shadow_router: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actual_decision: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    shadow_decision: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    agreement: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    tier_difference: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    model_difference: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cost_delta: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    latency_delta: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    routing_request: Mapped["RoutingRequest"] = relationship(back_populates="shadow_decisions")


class FallbackEvent(CreatedAtMixin, Base):
    """Records fallback triggers, recovery models, success outcomes, and recovery latency."""

    __tablename__ = "fallback_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("routing_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trigger_type: Mapped[str] = mapped_column(
        SAEnum(
            *[f.value for f in FallbackTrigger],
            name="fallback_trigger_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    action_taken: Mapped[str] = mapped_column(
        SAEnum(
            *[a.value for a in FallbackAction],
            name="fallback_action_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    original_model: Mapped[str] = mapped_column(String(128), nullable=False)
    fallback_model: Mapped[str] = mapped_column(String(128), nullable=False)
    outcome: Mapped[str] = mapped_column(
        SAEnum(
            *[o.value for o in FallbackOutcome],
            name="fallback_outcome_enum",
            native_enum=False,
            validate_strings=True,
        ),
        default=FallbackOutcome.RECOVERED.value,
        nullable=False,
        index=True,
    )
    recovery_success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    recovery_latency: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    routing_request: Mapped["RoutingRequest"] = relationship(back_populates="fallback_events")


class RoutingArtifact(CreatedAtMixin, Base):
    """Persists raw classifier outputs, router scores, candidate models, rejections, and debug traces."""

    __tablename__ = "routing_artifacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    artifact_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("routing_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    classifier_output: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    router_scores: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    candidate_models: Mapped[List[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    candidate_scores: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    rejection_reasons: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    debug_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    routing_request: Mapped["RoutingRequest"] = relationship(back_populates="artifacts")


@event.listens_for(RoutingRequest, "before_update")
def _prevent_completed_routing_update(_mapper, _connection, target: RoutingRequest) -> None:
    hist = inspect(target).attrs.status.history
    prior_status = hist.deleted[0] if hist.deleted else target.status
    if prior_status in TERMINAL_ROUTING_STATUSES:
        raise PermissionError(
            f"Completed RoutingRequest '{target.request_id}' is immutable and cannot be modified."
        )


@event.listens_for(RoutingRequest, "before_delete")
def _prevent_completed_routing_delete(_mapper, _connection, target: RoutingRequest) -> None:
    if target.status in TERMINAL_ROUTING_STATUSES:
        raise PermissionError(
            f"Completed RoutingRequest '{target.request_id}' is immutable and cannot be deleted."
        )


@event.listens_for(RoutingDecisionRecord, "before_update")
@event.listens_for(RoutingDecisionRecord, "before_delete")
def _prevent_decision_mutation(_mapper, _connection, target: RoutingDecisionRecord) -> None:
    raise PermissionError(
        f"RoutingDecisionRecord '{target.decision_id}' is append-only and immutable."
    )


@event.listens_for(RoutingArtifact, "before_update")
@event.listens_for(RoutingArtifact, "before_delete")
def _prevent_artifact_mutation(_mapper, _connection, target: RoutingArtifact) -> None:
    raise PermissionError(
        f"RoutingArtifact '{target.artifact_id}' is append-only and immutable."
    )
