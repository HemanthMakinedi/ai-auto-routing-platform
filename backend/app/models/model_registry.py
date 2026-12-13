"""ORM model for dynamic, non-hardcoded Model Registry entries."""

from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import Enum as SAEnum, Float, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import LatencyClass, ModelStatus, ModelTier

if TYPE_CHECKING:
    from app.models.routing import RoutingRequest


class ModelsRegistry(TimestampMixin, Base):
    """Configured LLM models categorized by tier, cost, context window, and latency."""

    __tablename__ = "models_registry"
    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uq_models_provider_name"),
        Index("ix_models_tier_status", "tier", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tier: Mapped[str] = mapped_column(
        SAEnum(
            *[t.value for t in ModelTier],
            name="model_tier_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        SAEnum(
            *[s.value for s in ModelStatus],
            name="model_status_enum",
            native_enum=False,
            validate_strings=True,
        ),
        default=ModelStatus.ENABLED.value,
        nullable=False,
        index=True,
    )
    context_window: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_per_million_tokens: Mapped[float] = mapped_column(Float, nullable=False)
    latency_class: Mapped[str] = mapped_column(
        SAEnum(
            *[lc.value for lc in LatencyClass],
            name="latency_class_enum",
            native_enum=False,
            validate_strings=True,
        ),
        default=LatencyClass.MEDIUM.value,
        nullable=False,
    )
    estimated_latency_ms: Mapped[float] = mapped_column(Float, default=250.0, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    routing_requests: Mapped[List["RoutingRequest"]] = relationship(back_populates="model")
