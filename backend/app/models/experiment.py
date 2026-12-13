"""ORM models for routing strategy experiments and benchmark comparison results."""

from typing import TYPE_CHECKING, Any, List, Optional

from sqlalchemy import Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.models.benchmark import RoutingBenchmarkDataset


class RoutingExperiment(CreatedAtMixin, Base):
    """Tracks versioned routing strategy experiments (RuleBased vs Scoring vs Hybrid)."""

    __tablename__ = "routing_experiments"
    __table_args__ = (
        UniqueConstraint("experiment_name", "version", name="uq_routing_exp_name_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experiment_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    experiment_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    strategy: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    config_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    results: Mapped[List["ExperimentResult"]] = relationship(
        back_populates="experiment",
        cascade="all, delete-orphan",
    )


class ExperimentResult(CreatedAtMixin, Base):
    """Stores accuracy, cost savings, latency savings, and fallback rate for an experiment run."""

    __tablename__ = "experiment_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    result_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("routing_experiments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dataset_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("routing_benchmark_datasets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    total_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    acceptable_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    overrouting_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    underrouting_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    avg_quality_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cost_savings: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    avg_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    latency_savings: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    fallback_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    experiment: Mapped["RoutingExperiment"] = relationship(back_populates="results")
    dataset: Mapped[Optional["RoutingBenchmarkDataset"]] = relationship(
        back_populates="experiment_results"
    )
