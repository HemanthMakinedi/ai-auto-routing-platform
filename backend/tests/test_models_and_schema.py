"""Phase 2 ORM, schema, seed data, audit immutability, and JSON logging tests."""

import json
import logging
import uuid

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import JsonFormatter
from app.core.security import REDACTED_VALUE, sanitize_mapping
from app.db.base import Base
from app.models.audit_log import AuditLog
from app.models.benchmark import RoutingBenchmarkDataset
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


async def test_all_14_tables_created(db_session: AsyncSession) -> None:
    expected_tables = {
        "analytics_snapshots",
        "models_registry",
        "routing_requests",
        "routing_decisions",
        "routing_evaluations",
        "shadow_decisions",
        "fallback_events",
        "routing_benchmark_datasets",
        "routing_benchmark_items",
        "routing_experiments",
        "experiment_results",
        "simulation_runs",
        "routing_configs",
        "routing_artifacts",
        "audit_logs",
    }
    assert set(Base.metadata.tables.keys()) == expected_tables

    conn = await db_session.connection()
    actual_tables = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    assert expected_tables.issubset(actual_tables)


async def test_seed_creates_routing_config_models_and_dataset(db_session: AsyncSession) -> None:
    cfg = await db_session.scalar(
        select(RoutingConfig).where(RoutingConfig.config_key == "default")
    )
    assert cfg is not None
    assert cfg.default_router == "hybrid"
    assert cfg.shadow_router == "rule_based"
    assert cfg.cost_weight + cfg.latency_weight + cfg.quality_weight == pytest.approx(1.0)
    assert cfg.confidence_threshold == pytest.approx(0.65)

    models = (await db_session.scalars(select(ModelsRegistry))).all()
    assert len(models) == 6
    assert {m.tier for m in models} == {"small", "medium", "large"}

    ds = await db_session.scalar(
        select(RoutingBenchmarkDataset).where(
            RoutingBenchmarkDataset.dataset_name == "routing-core-suite"
        )
    )
    assert ds is not None


async def test_relational_routing_graph_and_artifacts(db_session: AsyncSession) -> None:
    model = await db_session.scalar(
        select(ModelsRegistry).where(ModelsRegistry.tier == "small")
    )
    assert model is not None

    req = RoutingRequest(
        request_id=str(uuid.uuid4()),
        query="Translate hello to French",
        feature_values={"char_count": 25, "word_count": 4},
        complexity_score=0.15,
        classification="simple",
        confidence=0.92,
        classification_reason="Short translation query",
        router_strategy="hybrid",
        selected_tier="small",
        selected_model_id=model.id,
        selected_model=model.model_name,
        input_tokens=12,
        output_tokens=8,
        latency=88.5,
        cost=0.000003,
        cost_if_small=0.000003,
        cost_if_medium=0.000025,
        cost_if_large=0.0002,
        cost_savings=0.000197,
        cost_lost=0.0,
        cost_efficiency=0.985,
        trace_steps=[{"step": "classification", "tier": "simple"}],
    )
    db_session.add(req)
    await db_session.flush()

    db_session.add(
        RoutingDecisionRecord(
            decision_id=str(uuid.uuid4()),
            request_id=req.id,
            router_name="hybrid",
            selected_tier="small",
            selected_model=model.model_name,
            decision_reason="Low complexity score routed to small tier",
            confidence=0.92,
        )
    )
    db_session.add(
        RoutingEvaluation(
            evaluation_id=str(uuid.uuid4()),
            request_id=req.id,
            expected_tier="small",
            selected_tier="small",
            result="correct",
            quality_score=1.0,
            confidence_score=0.95,
            explanation="Exact tier match",
        )
    )
    db_session.add(
        ShadowDecision(
            shadow_id=str(uuid.uuid4()),
            request_id=req.id,
            actual_router="hybrid",
            shadow_router="rule_based",
            actual_decision={"tier": "small"},
            shadow_decision={"tier": "small"},
            agreement=True,
            cost_delta=0.0,
            latency_delta=0.0,
        )
    )
    db_session.add(
        FallbackEvent(
            event_id=str(uuid.uuid4()),
            request_id=req.id,
            trigger_type="timeout",
            action_taken="retry",
            reason="Simulated transient timeout",
            original_model=model.model_name,
            fallback_model=model.model_name,
            recovery_success=True,
            recovery_latency=32.0,
        )
    )
    db_session.add(
        RoutingArtifact(
            artifact_id=str(uuid.uuid4()),
            request_id=req.id,
            classifier_output={"tier": "simple", "score": 0.15},
            router_scores={"small": 0.94, "medium": 0.62, "large": 0.31},
            candidate_models=[{"model_name": model.model_name, "score": 0.94}],
            debug_data={"mode": "mock"},
        )
    )
    await db_session.commit()

    saved_art = await db_session.scalar(
        select(RoutingArtifact).where(RoutingArtifact.request_id == req.id)
    )
    assert saved_art is not None
    assert saved_art.classifier_output["tier"] == "simple"
    assert saved_art.router_scores["small"] == 0.94


async def test_unique_model_constraint_and_audit_immutability(db_session: AsyncSession) -> None:
    dup = ModelsRegistry(
        model_id=str(uuid.uuid4()),
        model_name="fast-mini-small",
        provider="mock-openai",
        tier="small",
        status="enabled",
        context_window=16384,
        cost_per_million_tokens=0.15,
        latency_class="low",
    )
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    audit = AuditLog(
        audit_id=str(uuid.uuid4()),
        entity="model_registry",
        entity_id="fast-mini-small",
        change_type="updated",
        actor="admin",
        previous_value={"status": "enabled"},
        new_value={"status": "disabled", "api_key": "sk-secret1234567890"},
    )
    db_session.add(audit)
    await db_session.commit()

    audit.actor = "tamper"
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()

    await db_session.delete(audit)
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()


def test_structured_json_logging_and_secret_scrubbing() -> None:
    cleaned = sanitize_mapping(
        {
            "api_key": "sk-test-secret-1234567890",
            "headers": {"Authorization": "Bearer supersecret.jwt"},
            "messages": ["Use Bearer another-secret-token"],
        }
    )
    assert cleaned["api_key"] == REDACTED_VALUE
    assert cleaned["headers"]["Authorization"] == REDACTED_VALUE
    assert "supersecret.jwt" not in str(cleaned)
    assert "another-secret-token" not in str(cleaned)

    formatter = JsonFormatter()
    rec = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Attempt with sk-proj-abcdef1234567890",
        args=(),
        exc_info=None,
    )
    parsed = json.loads(formatter.format(rec))
    assert parsed["level"] == "INFO"
    assert "sk-proj-abcdef1234567890" not in parsed["message"]
