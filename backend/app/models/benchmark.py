"""ORM models for versioned routing benchmark datasets and ground-truth items."""

from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import Enum as SAEnum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin
from app.models.enums import ComplexityTier, ModelTier

if TYPE_CHECKING:
    from app.models.experiment import ExperimentResult


class RoutingBenchmarkDataset(TimestampMixin, Base):
    """Versioned routing benchmark dataset."""

    __tablename__ = "routing_benchmark_datasets"
    __table_args__ = (
        UniqueConstraint("dataset_name", "dataset_version", name="uq_routing_ds_name_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    items: Mapped[List["RoutingBenchmarkItem"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
    )
    experiment_results: Mapped[List["ExperimentResult"]] = relationship(back_populates="dataset")


class RoutingBenchmarkItem(CreatedAtMixin, Base):
    """Individual query and expected tier inside a benchmark dataset."""

    __tablename__ = "routing_benchmark_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("routing_benchmark_datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    expected_tier: Mapped[str] = mapped_column(
        SAEnum(
            *[t.value for t in ModelTier],
            name="bench_expected_tier_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
    )
    expected_complexity: Mapped[str] = mapped_column(
        SAEnum(
            *[c.value for c in ComplexityTier],
            name="bench_expected_complexity_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
    )
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    dataset: Mapped["RoutingBenchmarkDataset"] = relationship(back_populates="items")
