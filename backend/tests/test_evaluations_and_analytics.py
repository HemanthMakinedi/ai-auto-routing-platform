"""Phase 5 tests for Routing Evaluation Engine, Cost Optimization, Analytics, and Snapshots."""

import pytest

from app.engines.evaluation_engine import RoutingEvaluationEngine
from app.models.enums import RoutingEvaluationResult


def test_routing_evaluation_engine_classifications_and_quality_scores() -> None:
    eng = RoutingEvaluationEngine()

    exact = eng.evaluate(expected_tier="small", selected_tier="small")
    assert exact.result == RoutingEvaluationResult.CORRECT
    assert exact.quality_score == 1.0
    assert not exact.is_overrouting
    assert not exact.is_underrouting

    acc = eng.evaluate(expected_tier="small", selected_tier="medium")
    assert acc.result == RoutingEvaluationResult.ACCEPTABLE
    assert acc.quality_score == pytest.approx(0.78)
    assert not acc.is_overrouting
    assert not acc.is_underrouting

    over = eng.evaluate(expected_tier="small", selected_tier="large")
    assert over.result == RoutingEvaluationResult.INCORRECT
    assert over.is_overrouting is True
    assert over.is_underrouting is False
    assert over.quality_score == pytest.approx(0.35)

    under = eng.evaluate(expected_tier="large", selected_tier="small")
    assert under.result == RoutingEvaluationResult.INCORRECT
    assert under.is_underrouting is True
    assert under.is_overrouting is False
    assert under.quality_score == 0.0


async def test_evaluations_cost_performance_routing_analytics_and_snapshots(
    client,
) -> None:
    # 1. Correct routing: simple -> small
    r_correct = (
        await client.post(
            "/api/v1/route",
            json={
                "query": "Translate hello to French",
                "router_strategy": "hybrid",
                "expected_tier": "small",
            },
        )
    ).json()

    # 2. Acceptable 1-tier buffer: expected small, actual medium via low confidence
    r_accept = (
        await client.post(
            "/api/v1/route",
            json={
                "query": "Wait ok?",
                "router_strategy": "rule_based",
                "confidence_threshold": 0.99,
                "expected_tier": "small",
            },
        )
    ).json()
    assert r_accept["selected_tier"] == "medium"

    # 3. Overrouting: complex query forced against expected_tier="small"
    r_over = (
        await client.post(
            "/api/v1/route",
            json={
                "query": "Design a fault-tolerant distributed banking architecture with consensus.",
                "router_strategy": "hybrid",
                "expected_tier": "small",
            },
        )
    ).json()
    assert r_over["selected_tier"] == "large"

    # 4. Underrouting: simple query routed to small evaluated against expected_tier="large" + timeout (no fallback)
    r_under = (
        await client.post(
            "/api/v1/route",
            json={
                "query": "What is 2+2?",
                "router_strategy": "scoring",
                "expected_tier": "large",
                "enable_fallback": False,
                "simulate_fault": "timeout",
            },
        )
    ).json()
    assert r_under["selected_tier"] == "small"

    # Check GET /api/v1/evaluations & filters
    all_evals = (await client.get("/api/v1/evaluations")).json()
    assert all_evals["total"] == 4
    one_id = all_evals["items"][0]["evaluation_id"]
    assert (await client.get(f"/api/v1/evaluations/{one_id}")).status_code == 200
    assert (await client.get("/api/v1/evaluations/missing")).status_code == 404

    over_evals = (
        await client.get("/api/v1/evaluations", params={"is_overrouting": "true"})
    ).json()
    assert over_evals["total"] == 1
    assert over_evals["items"][0]["result"] == "incorrect"

    under_evals = (
        await client.get("/api/v1/evaluations", params={"is_underrouting": "true"})
    ).json()
    assert under_evals["total"] == 1
    assert under_evals["items"][0]["result"] == "incorrect"

    # Check /analytics/routing
    routing_stats = (await client.get("/api/v1/analytics/routing")).json()
    assert routing_stats["total_evaluations"] == 4
    assert routing_stats["correct_count"] == 1
    assert routing_stats["acceptable_count"] == 1
    assert routing_stats["incorrect_count"] == 2
    assert routing_stats["routing_accuracy_percent"] == 25.0
    assert routing_stats["acceptable_routing_rate_percent"] == 25.0
    assert routing_stats["incorrect_routing_rate_percent"] == 50.0
    assert routing_stats["overrouting_rate_percent"] == 25.0
    assert routing_stats["underrouting_rate_percent"] == 25.0
    assert routing_stats["avg_quality_score"] == pytest.approx((1.0 + 0.78 + 0.35 + 0.0) / 4, abs=1e-3)

    # Check separated /analytics/cost fields
    cost_stats = (await client.get("/api/v1/analytics/cost")).json()
    assert cost_stats["total_requests"] == 4
    assert cost_stats["potential_cost"] > cost_stats["actual_cost"]
    assert cost_stats["cost_savings"] > 0
    assert cost_stats["cost_lost"] > 0
    assert cost_stats["cost_efficiency_percent"] > 0
    assert "small" in cost_stats["savings_by_tier"]
    assert "hybrid" in cost_stats["savings_by_strategy"]
    assert len(cost_stats["cost_trends"]) >= 1

    # Check /analytics/performance percentiles & timeout rate
    perf = (await client.get("/api/v1/analytics/performance")).json()
    assert perf["total_requests"] == 4
    assert perf["p50_latency_ms"] > 0
    assert perf["p95_latency_ms"] >= perf["p50_latency_ms"]
    assert perf["p99_latency_ms"] >= perf["p95_latency_ms"]
    assert perf["timeout_rate_percent"] == 25.0

    # Check /analytics/overview
    ov = (await client.get("/api/v1/analytics/overview")).json()
    assert ov["total_requests"] == 4
    assert ov["completed_requests"] == 3
    assert ov["failed_requests"] == 1
    assert ov["actual_cost"] == pytest.approx(cost_stats["actual_cost"])
    assert ov["potential_cost"] == pytest.approx(cost_stats["potential_cost"])

    # Check Snapshot persistence across routing, cost, performance
    for snap_type in ("routing", "cost", "performance"):
        snap_resp = await client.post(
            "/api/v1/analytics/snapshots",
            json={"snapshot_type": snap_type, "scope_key": "global"},
        )
        assert snap_resp.status_code == 201
        assert snap_resp.json()["snapshot_type"] == snap_type

    snaps_list = (await client.get("/api/v1/analytics/snapshots")).json()
    assert len(snaps_list) == 3
    _ = (r_correct, r_accept, r_over, r_under)
