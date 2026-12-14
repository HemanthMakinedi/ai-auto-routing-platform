"""Phase 3 tests for BaseRouter, RuleBased, Scoring, Hybrid, Fault Provider, and immutability."""

import pytest
from sqlalchemy import select

from app.models.enums import ModelTier, RouterStrategy, RoutingStatus
from app.models.routing import RoutingArtifact, RoutingDecisionRecord, RoutingRequest
from app.routing.base import CandidateModelSpec, NoEligibleModelError, RoutingContext
from app.routing.hybrid import HybridRouter
from app.routing.provider import (
    MockExecutionProvider,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from app.routing.rule_based import RuleBasedRouter
from app.routing.scoring import ScoringRouter


def _sample_models() -> list[CandidateModelSpec]:
    return [
        CandidateModelSpec(
            db_id=1,
            model_id="m-small",
            model_name="fast-mini-small",
            provider="mock-openai",
            tier="small",
            status="enabled",
            context_window=16384,
            cost_per_million_tokens=0.15,
            latency_class="low",
            estimated_latency_ms=90.0,
        ),
        CandidateModelSpec(
            db_id=2,
            model_id="m-medium",
            model_name="balanced-pro-medium",
            provider="mock-openai",
            tier="medium",
            status="enabled",
            context_window=65536,
            cost_per_million_tokens=1.25,
            latency_class="medium",
            estimated_latency_ms=240.0,
        ),
        CandidateModelSpec(
            db_id=3,
            model_id="m-large",
            model_name="frontier-reasoning-large",
            provider="mock-openai",
            tier="large",
            status="enabled",
            context_window=200000,
            cost_per_million_tokens=10.0,
            latency_class="high",
            estimated_latency_ms=680.0,
        ),
        CandidateModelSpec(
            db_id=4,
            model_id="m-disabled",
            model_name="retired-small",
            provider="mock-legacy",
            tier="small",
            status="disabled",
            context_window=8192,
            cost_per_million_tokens=0.05,
            latency_class="low",
            estimated_latency_ms=60.0,
        ),
    ]


def test_rule_based_scoring_and_hybrid_routers() -> None:
    models = _sample_models()
    simple_ctx = RoutingContext(
        request_id="req-simple",
        query="What is 2+2?",
        estimated_tokens=10,
        complexity_score=0.15,
        classification="simple",
        confidence_score=0.92,
        classification_reason="Short math lookup",
    )
    complex_ctx = RoutingContext(
        request_id="req-complex",
        query="Design a fault-tolerant banking architecture.",
        estimated_tokens=120,
        complexity_score=0.88,
        classification="complex",
        confidence_score=0.90,
        classification_reason="Distributed system design",
    )

    for router in (RuleBasedRouter(), ScoringRouter(), HybridRouter()):
        d_simple = router.route(simple_ctx, models)
        assert d_simple.selected_tier == ModelTier.SMALL
        assert d_simple.selected_model == "fast-mini-small"
        assert "mock-legacy/retired-small" in d_simple.rejection_reasons
        assert d_simple.candidate_scores

        d_complex = router.route(complex_ctx, models)
        assert d_complex.selected_tier == ModelTier.LARGE
        assert d_complex.selected_model == "frontier-reasoning-large"

    # Low-confidence simple query escalates cleanly in RuleBased and Hybrid
    uncertain_ctx = RoutingContext(
        request_id="req-uncertain",
        query="Maybe ok?",
        estimated_tokens=8,
        complexity_score=0.20,
        classification="simple",
        confidence_score=0.40,
        classification_reason="Low confidence",
        confidence_threshold=0.65,
    )
    assert RuleBasedRouter().route(uncertain_ctx, models).selected_tier == ModelTier.MEDIUM
    assert HybridRouter().route(uncertain_ctx, models).selected_tier in {
        ModelTier.MEDIUM,
        ModelTier.LARGE,
    }

    # Oversized context exceeding all models raises NoEligibleModelError
    huge_ctx = RoutingContext(
        request_id="req-huge",
        query="Huge context",
        estimated_tokens=500_000,
        complexity_score=0.8,
        classification="complex",
        confidence_score=0.9,
        classification_reason="Oversized tokens",
    )
    with pytest.raises(NoEligibleModelError):
        HybridRouter().route(huge_ctx, models)


async def test_mock_provider_fault_injection() -> None:
    provider = MockExecutionProvider(slow_delay_seconds=0.01)
    model = _sample_models()[0]

    with pytest.raises(ProviderTimeoutError):
        await provider.execute(
            query="hi", model=model, timeout_seconds=5.0, simulate_fault="timeout"
        )
    with pytest.raises(ProviderRateLimitError):
        await provider.execute(
            query="hi", model=model, timeout_seconds=5.0, simulate_fault="rate_limit"
        )
    with pytest.raises(ProviderError):
        await provider.execute(
            query="hi", model=model, timeout_seconds=5.0, simulate_fault="provider_error"
        )

    slow_res = await provider.execute(
        query="hi", model=model, timeout_seconds=5.0, simulate_fault="slow_response"
    )
    assert slow_res.latency_ms > model.estimated_latency_ms


async def test_api_route_strategies_artifacts_and_immutability(
    client, db_session
) -> None:
    for strategy in ("rule_based", "scoring", "hybrid"):
        resp = await client.post(
            "/api/v1/route",
            json={
                "query": "Translate hello to Spanish",
                "router_strategy": strategy,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == RoutingStatus.COMPLETED.value
        assert data["router_strategy"] == strategy
        assert data["selected_tier"] == "small"
        assert data["cost_savings"] > 0
        assert len(data["decisions"]) == 1
        assert len(data["artifacts"]) == 1
        art = data["artifacts"][0]
        assert len(art["candidate_models"]) == 6
        assert art["candidate_scores"]
        assert art["rejection_reasons"]

    # Complex query routes to large and records fault handling when timeout simulated without fallback
    complex_resp = await client.post(
        "/api/v1/route",
        json={
            "query": "Design a fault-tolerant distributed banking system with multi-region active replication.",
            "router_strategy": "hybrid",
            "enable_fallback": False,
            "simulate_fault": "timeout",
        },
    )
    assert complex_resp.status_code == 201
    complex_data = complex_resp.json()
    assert complex_data["selected_tier"] == "large"
    assert complex_data["status"] == RoutingStatus.FAILED.value
    assert complex_data["artifacts"][0]["debug_data"]["trigger_type"] == "timeout"

    # Lookup & list pagination + enum validation
    req_id = complex_data["request_id"]
    get_resp = await client.get(f"/api/v1/route/{req_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["request_id"] == req_id

    list_resp = await client.get("/api/v1/route", params={"router_strategy": "hybrid"})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 2

    bad_filter = await client.get("/api/v1/route", params={"status": "bogus_state"})
    assert bad_filter.status_code == 422

    # Completed RoutingRequest, Decision, and Artifact are immutable in DB
    completed_row = await db_session.scalar(
        select(RoutingRequest).where(RoutingRequest.status == RoutingStatus.COMPLETED.value)
    )
    assert completed_row is not None
    completed_row.selected_tier = "large"
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()

    await db_session.delete(completed_row)
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()

    dec = await db_session.scalar(select(RoutingDecisionRecord))
    dec.decision_reason = "tamper"
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()

    art_row = await db_session.scalar(select(RoutingArtifact))
    art_row.router_scores = {}
    with pytest.raises(PermissionError, match="immutable"):
        await db_session.flush()
    await db_session.rollback()


def test_provider_response_validation_rejects_missing_choices(monkeypatch):
    import asyncio
    import httpx
    from app.core.config import Settings
    from app.routing.provider import OpenAICompatibleProvider, ProviderError

    class FakeResponse:
        status_code = 200
        def json(self):
            return {"choices": []}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def post(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    provider = OpenAICompatibleProvider(Settings(llm_api_key="test-key"))
    model = _sample_models()[0]
    with pytest.raises(ProviderError, match="completion choices"):
        asyncio.run(provider.execute(
            query="test", model=model, timeout_seconds=1
        ))
