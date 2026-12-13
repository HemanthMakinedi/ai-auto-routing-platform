"""ORM model package exports ensuring Alembic discovers all 15 tables."""

from app.models.analytics_snapshot import AnalyticsSnapshot
from app.models.audit_log import AuditLog
from app.models.benchmark import RoutingBenchmarkDataset, RoutingBenchmarkItem
from app.models.experiment import ExperimentResult, RoutingExperiment
from app.models.model_registry import ModelsRegistry
from app.models.routing import (
    FallbackEvent,
    RoutingArtifact,
    RoutingDecisionRecord,
    RoutingEvaluation,
    RoutingRequest,
    ShadowDecision,
)
from app.models.routing_config import RoutingConfig
from app.models.simulation import SimulationRun

__all__ = [
    "AnalyticsSnapshot",
    "AuditLog",
    "ExperimentResult",
    "FallbackEvent",
    "ModelsRegistry",
    "RoutingArtifact",
    "RoutingBenchmarkDataset",
    "RoutingBenchmarkItem",
    "RoutingConfig",
    "RoutingDecisionRecord",
    "RoutingEvaluation",
    "RoutingExperiment",
    "RoutingRequest",
    "ShadowDecision",
    "SimulationRun",
]
