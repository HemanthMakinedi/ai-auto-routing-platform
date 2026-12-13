"""Phase 6 tests for Shadow Routing, Fallback Engine, Offline Simulator, Datasets, and Experiments."""

import pytest


async def test_shadow_routing_agreement_tier_model_diff_and_analytics(client) -> None:
    # Exact agreement case: rule_based vs hybrid on simple translation
    agree_resp = await client.post(
        "/api/v1/route",
        json={
            "query": "Translate hello to Spanish",
            "router_strategy": "rule_based",
            "shadow_router": "hybrid",
        },
    )
    assert agree_resp.status_code == 201
    agree_data = agree_resp.json()
    assert agree_data["router_strategy"] == "rule_based"
    assert len(agree_data["shadow_decisions"]) == 1
    s1 = agree_data["shadow_decisions"][0]
    assert s1["agreement"] is True
    assert s1["tier_difference"] is False
    assert s1["model_difference"] is False

    # Divergence case: rule_based escalates low-confidence query small->medium while scoring picks small
    div_resp = await client.post(
        "/api/v1/route",
        json={
            "query": "Maybe ok?",
            "router_strategy": "rule_based",
            "shadow_router": "scoring",
            "confidence_threshold": 0.99,
        },
    )
    assert div_resp.status_code == 201
    s2 = div_resp.json()["shadow_decisions"][0]
    assert s2["agreement"] is False
    assert s2["tier_difference"] is True
    assert s2["model_difference"] is True

    shadow_list = (await client.get("/api/v1/shadow")).json()
    assert shadow_list["total"] == 2
    one_id = shadow_list["items"][0]["shadow_id"]
    assert (await client.get(f"/api/v1/shadow/{one_id}")).status_code == 200
    assert (await client.get("/api/v1/shadow/missing")).status_code == 404

    analytics = (await client.get("/api/v1/shadow/analytics")).json()
    assert analytics["total_comparisons"] == 2
    assert analytics["exact_agreements"] == 1
    assert analytics["disagreements"] == 1
    assert analytics["agreement_rate_percent"] == 50.0
    assert analytics["tier_difference_count"] == 1
    assert analytics["model_difference_count"] == 1


async def test_fallback_engine_outcomes_recovered_partial_and_failed(client) -> None:
    # 1. Timeout retry -> recovered
    r_timeout = (
        await client.post(
            "/api/v1/route",
            json={
                "query": "What is 2+2?",
                "router_strategy": "hybrid",
                "simulate_fault": "timeout",
            },
        )
    ).json()
    assert r_timeout["status"] == "completed"
    assert r_timeout["fallback_used"] is True
    assert r_timeout["fallback_events"][0]["outcome"] == "recovered"
    assert r_timeout["fallback_events"][0]["action_taken"] == "retry"

    # 2. Rate limit same-tier peer -> recovered
    r_rate = (
        await client.post(
            "/api/v1/route",
            json={
                "query": "Translate good morning to French",
                "router_strategy": "hybrid",
                "simulate_fault": "rate_limit",
            },
        )
    ).json()
    assert r_rate["status"] == "completed"
    assert r_rate["fallback_events"][0]["outcome"] == "recovered"
    assert r_rate["fallback_events"][0]["action_taken"] == "alternative_model"
    assert (
        r_rate["fallback_events"][0]["fallback_model"]
        != r_rate["fallback_events"][0]["original_model"]
    )

    # 3. Provider error tier escalation -> partially_recovered
    r_esc = (
        await client.post(
            "/api/v1/route",
            json={
                "query": "Define latency in simple terms.",
                "router_strategy": "hybrid",
                "simulate_fault": "provider_error",
            },
        )
    ).json()
    assert r_esc["status"] == "completed"
    assert r_esc["fallback_events"][0]["outcome"] == "partially_recovered"
    assert r_esc["fallback_events"][0]["action_taken"] == "escalate_tier"

    # 4. Double fault -> failed
    r_fail = (
        await client.post(
            "/api/v1/route",
            json={
                "query": "What is 3+3?",
                "router_strategy": "hybrid",
                "simulate_fault": "provider_error",
                "simulate_fallback_fault": "provider_error",
            },
        )
    ).json()
    assert r_fail["status"] == "failed"
    assert r_fail["fallback_events"][0]["outcome"] == "failed"
    assert r_fail["fallback_events"][0]["recovery_success"] is False

    fb_stats = (await client.get("/api/v1/fallbacks")).json()
    assert fb_stats["total_events"] == 4
    assert fb_stats["recovered_count"] == 2
    assert fb_stats["partially_recovered_count"] == 1
    assert fb_stats["failed_count"] == 1
    assert fb_stats["recovery_success_rate_percent"] == 75.0


async def test_offline_simulator_100_500_1000_baseline_and_traces(client) -> None:
    for count in (100, 500, 1000):
        resp = await client.post(
            "/api/v1/simulations/run",
            json={
                "strategy": "hybrid",
                "request_count": count,
                "simulated_fault_rate": 0.05,
            },
        )
        assert resp.status_code == 201
        sim = resp.json()
        assert sim["request_count"] == count
        assert "always_large_model" in sim["baseline_model_name"]
        assert sim["baseline_large_cost"] > sim["estimated_cost"]
        assert sim["estimated_savings"] > 0
        assert sim["estimated_latency_savings_ms"] > 0
        assert sim["tier_distribution"]["small"] > 0
        assert sim["trace_data"] is not None
        assert len(sim["trace_data"]["classification_outputs"]) >= 1
        assert len(sim["trace_data"]["routing_decisions"]) >= 1
        assert len(sim["trace_data"]["candidate_scores"]) >= 1

    sim_list = (await client.get("/api/v1/simulations")).json()
    assert len(sim_list) == 3
    one_sim = await client.get(f"/api/v1/simulations/{sim_list[0]['simulation_id']}")
    assert one_sim.status_code == 200


async def test_datasets_crud_and_experiment_ab_comparisons(client) -> None:
    # Upload new dataset version 1.0.0 & auto-bumped 1.0.1
    up1 = (
        await client.post(
            "/api/v1/datasets/upload",
            json={
                "dataset_name": "exp-routing-bench",
                "cases": [
                    {"query": "Translate yes to German", "expected_tier": "small"},
                    {"query": "Extract order_id and total into strict JSON.", "expected_tier": "medium"},
                    {
                        "query": "Design a fault-tolerant distributed ledger architecture with consensus and replication.",
                        "expected_tier": "large",
                    },
                ],
            },
        )
    ).json()
    assert up1["dataset_version"] == "1.0.0"

    exp = await client.get(f"/api/v1/datasets/{up1['dataset_id']}/export")
    assert exp.status_code == 200
    assert len(exp.json()["items"]) == 3

    up2 = (
        await client.put(
            f"/api/v1/datasets/{up1['dataset_id']}",
            json={"dataset_version": "2.0.0", "description": "Frozen v2"},
        )
    ).json()
    assert up2["dataset_version"] == "2.0.0"

    # Run Experiment A (scoring skewed heavily toward cost) vs Experiment B (hybrid balanced)
    exp_a = (
        await client.post(
            "/api/v1/experiments",
            json={
                "experiment_name": "exp-scoring-cheap",
                "strategy": "scoring",
                "version": "v1",
                "dataset_id": up2["dataset_id"],
                "cost_weight": 0.95,
                "quality_weight": 0.03,
                "latency_weight": 0.02,
                "simulated_fault_rate": 0.25,
            },
        )
    ).json()
    exp_b = (
        await client.post(
            "/api/v1/experiments",
            json={
                "experiment_name": "exp-hybrid-balanced",
                "strategy": "hybrid",
                "version": "v1",
                "dataset_id": up2["dataset_id"],
                "simulated_fault_rate": 0.0,
            },
        )
    ).json()

    assert exp_b["results"][0]["accuracy"] >= exp_a["results"][0]["accuracy"]

    comp_resp = await client.get(
        "/api/v1/experiments/compare",
        params={
            "experiment_a_id": exp_a["experiment_id"],
            "experiment_b_id": exp_b["experiment_id"],
        },
    )
    assert comp_resp.status_code == 200
    comp = comp_resp.json()
    assert "accuracy_delta" in comp
    assert "cost_delta" in comp
    assert "latency_delta" in comp
    assert "quality_delta" in comp
    assert "fallback_delta" in comp
    assert comp["fallback_delta"] <= 0
    _ = pytest
