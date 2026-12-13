"""ORM model for offline routing simulator runs."""

from typing import Any, Optional

from sqlalchemy import Float, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin


class SimulationRun(CreatedAtMixin, Base):
    """Stores offline simulation metrics (100 / 500 / 1000 requests)."""

    __tablename__ = "simulation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    simulation_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    strategy: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False)
    tier_distribution: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_large_cost: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_model_name: Mapped[str] = mapped_column(
        String(128), default="always_large_model", nullable=False
    )
    estimated_savings: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    baseline_large_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    estimated_latency_savings_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    estimated_quality_impact: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    estimated_fallback_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    summary_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    trace_data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
