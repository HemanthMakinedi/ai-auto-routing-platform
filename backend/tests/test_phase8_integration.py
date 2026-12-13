"""Phase 8 end-to-end backend lifecycle and cross-subsystem consistency integration tests."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.experiment import ExperimentResult, RoutingExperiment
from app.models.routing import (
    FallbackEvent,
    RoutingArtifact,
    RoutingEvaluation,
    RoutingRequest,
    ShadowDecision,
)
from app.models.simulation import SimulationRun


async def test_phase8_full_routing_lifecycle_and_trace_consistency(
    client, db_session: AsyncSession
) -> None:
    """Validate Model Registry -> Classification -> Routing -> Shadow -> Fallback -> Evaluation -> Analytics."""
    # 1. Model Registry lifecycle: create, update, disable, re-enable
    create_model_resp = await client.post(
        "/api/v1/models",
        json={
            "model_name": "p8-ultra-mini",
            "provider": "mock-openai",
            "tier": "small",
            "status": "enabled",
            "context_window": 32768,
            "cost_per_million_tokens": 0.05,
            "latency_class": "low",
            "estimated_latency_ms": 60.0,
            "description": "Phase 8 ultra-fast small model",
        },
    )
    assert create_model_resp.status_code == 201
    created_model = create_model_resp.json()
    model_id = created_model["model_id"]

    update_resp = await client.put(
        f"/api/v1/models/{model_id}",
        json={"cost_per_million_tokens": 0.04, "description": "Updated Phase 8 model"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["cost_per_million_tokens"] == pytest.approx(0.04)

    disable_resp = await client.post(f"/api/v1/models/{model_id}/disable")
    assert disable_resp.status_code == 200
    assert disable_resp.json()["status"] == "disabled"

    enable_resp = await client.post(f"/api/v1/models/{model_id}/enable")
    assert enable_resp.status_code == 200
    assert enable_resp.json()["status"] == "enabled"

    # 2. Submit healthy simple query with Shadow Routing + Expected Tier Evaluation
    route_agree = await client.post(
        "/api/v1/route",
        json={
            "query": "Translate hello to French",
            "router_strategy": "hybrid",
            "shadow_router": "rule_based",
            "expected_tier": "small",
        },
    )
    assert route_agree.status_code == 201
    r1 = route_agree.json()
    req1_id = r1["request_id"]
    assert r1["status"] == "completed"
    assert r1["classification"] == "simple"
    assert r1["selected_tier"] == "small"
    assert r1["evaluations"][0]["result"] == "correct"
    assert r1["cost_savings"] > 0

    # Verify full Routing Trace consistency from GET /api/v1/route/{id}
    trace1 = (await client.get(f"/api/v1/route/{req1_id}")).json()
    assert trace1["feature_values"] is not None
    assert "features" in trace1["feature_values"]
    assert len(trace1["artifacts"]) == 1
    art1 = trace1["artifacts"][0]
    assert art1["classifier_output"]["tier"] == "simple"
    assert isinstance(art1["candidate_scores"], dict) and len(art1["candidate_scores"]) >= 1
    assert trace1["decisions"][0]["selected_model"] == trace1["selected_model"]
    assert len(trace1["shadow_decisions"]) == 1
    sh1 = trace1["shadow_decisions"][0]
    assert sh1["agreement"] is True
    assert sh1["tier_difference"] is False
    assert sh1["model_difference"] is False

    # 3. Submit query triggering fallback + shadow divergence
    route_fb = await client.post(
        "/api/v1/route",
        json={
            "query": "Extract customer name and invoice_id into JSON.",
            "router_strategy": "rule_based",
            "shadow_router": "scoring",
            "confidence_threshold": 0.99,
            "expected_tier": "medium",
            "simulate_fault": "timeout",
        },
    )
    assert route_fb.status_code == 201
    r2 = route_fb.json()
    assert r2["fallback_used"] is True
    assert len(r2["fallback_events"]) == 1
    assert r2["fallback_events"][0]["outcome"] == "recovered"
    assert len(r2["shadow_decisions"]) == 1

    # Verify DB persistence parity
    req_count = await db_session.scalar(select(func.count(RoutingRequest.id)))
    eval_count = await db_session.scalar(select(func.count(RoutingEvaluation.id)))
    shadow_count = await db_session.scalar(select(func.count(ShadowDecision.id)))
    fb_count = await db_session.scalar(select(func.count(FallbackEvent.id)))
    art_count = await db_session.scalar(select(func.count(RoutingArtifact.id)))
    assert req_count == 2
    assert eval_count == 2
    assert shadow_count == 2
    assert fb_count == 1
    assert art_count == 2

    # Verify Analytics endpoints match persisted database records
    overview = (await client.get("/api/v1/analytics/overview")).json()
    assert overview["total_requests"] == 2
    assert overview["completed_requests"] == 2
    assert overview["cost_savings"] > 0
    assert overview["fallback_rate_percent"] == pytest.approx(50.0)

    routing_stats = (await client.get("/api/v1/analytics/routing")).json()
    assert routing_stats["total_evaluations"] == 2

    cost_stats = (await client.get("/api/v1/analytics/cost")).json()
    assert cost_stats["total_requests"] == 2
    assert cost_stats["actual_cost"] == pytest.approx(r1["cost"] + r2["cost"], rel=1e-4)

    perf_stats = (await client.get("/api/v1/analytics/performance")).json()
    assert perf_stats["total_requests"] == 2
    assert perf_stats["p95_latency_ms"] >= perf_stats["p50_latency_ms"]

    shadow_stats = (await client.get("/api/v1/shadow/analytics")).json()
    assert shadow_stats["total_comparisons"] == 2

    fb_stats = (await client.get("/api/v1/fallbacks")).json()
    assert fb_stats["total_events"] == 1
    assert fb_stats["recovered_count"] == 1


async def test_phase8_simulator_and_three_strategy_experiment_flow(
    client, db_session: AsyncSession
) -> None:
    """Validate Simulator persistence + trace_data and RuleBased/Scoring/Hybrid experiment comparison."""
    # Simulator end-to-end: run 100-request simulation and inspect DB + API
    sim_resp = await client.post(
        "/api/v1/simulations/run",
        json={"strategy": "hybrid", "request_count": 100, "simulated_fault_rate": 0.05},
    )
    assert sim_resp.status_code == 201
    sim_data = sim_resp.json()
    assert "always_large_model" in sim_data["baseline_model_name"]
    assert sim_data["estimated_savings"] == pytest.approx(
        sim_data["baseline_large_cost"] - sim_data["estimated_cost"], rel=1e-4
    )
    assert sim_data["trace_data"] is not None
    assert len(sim_data["trace_data"]["classification_outputs"]) >= 1
    assert len(sim_data["trace_data"]["routing_decisions"]) >= 1
    assert len(sim_data["trace_data"]["candidate_scores"]) >= 1

    sim_db_count = await db_session.scalar(select(func.count(SimulationRun.id)))
    assert sim_db_count == 1

    # Experiments end-to-end: run RuleBased, Scoring, and Hybrid against the seeded dataset
    datasets = (await client.get("/api/v1/datasets")).json()
    assert len(datasets) >= 1
    dataset_id = datasets[0]["dataset_id"]

    created_exps = {}
    for strategy in ("rule_based", "scoring", "hybrid"):
        resp = await client.post(
            "/api/v1/experiments",
            json={
                "experiment_name": f"Phase8 {strategy}",
                "strategy": strategy,
                "version": "v1.0",
                "dataset_id": dataset_id,
                "simulated_fault_rate": 0.0,
            },
        )
        assert resp.status_code == 201
        created_exps[strategy] = resp.json()

    exp_db_count = await db_session.scalar(select(func.count(RoutingExperiment.id)))
    res_db_count = await db_session.scalar(select(func.count(ExperimentResult.id)))
    assert exp_db_count == 3
    assert res_db_count == 3

    comp_rb_hy = (
        await client.get(
            "/api/v1/experiments/compare",
            params={
                "experiment_a_id": created_exps["rule_based"]["experiment_id"],
                "experiment_b_id": created_exps["hybrid"]["experiment_id"],
            },
        )
    ).json()
    assert "accuracy_delta" in comp_rb_hy
    assert "cost_delta" in comp_rb_hy
    assert "latency_delta" in comp_rb_hy
    assert "quality_delta" in comp_rb_hy
    assert "fallback_delta" in comp_rb_hy
    assert comp_rb_hy["winner"]
