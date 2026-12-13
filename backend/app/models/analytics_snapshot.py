"""ORM model for persisted analytics snapshots (`routing`, `cost`, `performance`)."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, utc_now


class AnalyticsSnapshot(CreatedAtMixin, Base):
    """Stores computed point-in-time analytics snapshots."""

    __tablename__ = "analytics_snapshots"
    __table_args__ = (
        Index("ix_routing_snapshots_type_scope", "snapshot_type", "scope_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    snapshot_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    scope_key: Mapped[str] = mapped_column(String(128), default="global", nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
