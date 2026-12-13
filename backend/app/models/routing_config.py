"""ORM model for runtime routing configuration (`routing_configs`)."""

from typing import Optional

from sqlalchemy import Boolean, Enum as SAEnum, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import RouterStrategy


class RoutingConfig(TimestampMixin, Base):
    """Stores runtime router selection, shadow router, multi-objective weights, and thresholds."""

    __tablename__ = "routing_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    config_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    config_key: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, default="default", index=True
    )
    default_router: Mapped[str] = mapped_column(
        SAEnum(
            *[r.value for r in RouterStrategy],
            name="config_default_router_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        default=RouterStrategy.HYBRID.value,
    )
    shadow_router: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    cost_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.35)
    latency_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.25)
    quality_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.40)
    confidence_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.65)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
