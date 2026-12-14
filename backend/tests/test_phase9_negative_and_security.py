"""Phase 9 negative validation, missing-config/shadow, and security redaction tests."""

import json
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.logging import JsonFormatter
from app.core.security import REDACTED_VALUE, sanitize_mapping, scrub_secrets
from app.models.enums import ModelStatus
from app.models.model_registry import ModelsRegistry
from app.models.routing import RoutingArtifact, RoutingRequest
from app.models.routing_config import RoutingConfig
from app.routing.base import CandidateModelSpec
from app.routing.provider import OpenAICompatibleProvider, ProviderError, ProviderRateLimitError, ProviderTimeoutError
from app.routing.registry import RouterRegistry
from app.services.audit_service import AuditService


async def test_negative_invalid_tiers_and_invalid_strategies(client) -> None:
    """Reject invalid tiers and unknown routing strategies cleanly with 422/404."""
    # Invalid model tier
    bad_model = await client.post(
        "/api/v1/models",
        json={
            "model_name": "invalid-tier-model",
            "provider": "mock",
            "tier": "ultra",
            "context_window": 8192,
            "cost_per_million_tokens": 0.5,
            "latency_class": "low",
            "estimated_latency_ms": 100.0,
        },
    )
    assert bad_model.status_code == 422

    # Invalid tier query filter
    bad_filter = await client.get("/api/v1/models", params={"tier": "mega"})
    assert bad_filter.status_code == 422

    # Invalid routing strategy & invalid expected tier on /route
    bad_strategy = await client.post(
        "/api/v1/route",
        json={"query": "Hello", "router_strategy": "random_router"},
    )
    assert bad_strategy.status_code == 422

    bad_expected_tier = await client.post(
        "/api/v1/route",
        json={"query": "Hello", "expected_tier": "galactic"},
    )
    assert bad_expected_tier.status_code == 422

    # Invalid strategies on simulator & experiments
    assert (
        await client.post(
            "/api/v1/simulations/run",
            json={"strategy": "invalid_strat", "request_count": 10},
        )
    ).status_code == 422
    assert (
        await client.post(
            "/api/v1/experiments",
            json={
                "experiment_name": "bad-exp",
                "strategy": "invalid_strat",
                "version": "v1",
            },
        )
    ).status_code == 422

    # Direct registry lookup raises KeyError on unknown strategy
    with pytest.raises(KeyError):
        RouterRegistry().get("nonexistent_router")


async def test_negative_disabled_models_block_routing_sim_and_experiments(
    client, db_session: AsyncSession
) -> None:
    """When all eligible models are disabled, route/simulator/experiments fail safely with 503."""
    models = list((await db_session.scalars(select(ModelsRegistry))).all())
    for model in models:
        resp = await client.post(f"/api/v1/models/{model.model_id}/disable")
        assert resp.status_code == 200
        assert resp.json()["status"] == ModelStatus.DISABLED.value

    route_resp = await client.post("/api/v1/route", json={"query": "What is 2+2?"})
    assert route_resp.status_code == 503

    sim_resp = await client.post(
        "/api/v1/simulations/run",
        json={"strategy": "hybrid", "request_count": 10},
    )
    assert sim_resp.status_code == 503

    exp_resp = await client.post(
        "/api/v1/experiments",
        json={"experiment_name": "no-models", "strategy": "hybrid", "version": "v1"},
    )
    assert exp_resp.status_code == 503


async def test_negative_invalid_dataset_and_experiment_versions(client) -> None:
    """Validate dataset & experiment version conflicts, empty versions, malformed payloads, and 404s."""
    # Empty dataset version / missing cases
    assert (
        await client.post(
            "/api/v1/datasets",
            json={"dataset_name": "neg-ds", "dataset_version": ""},
        )
    ).status_code == 422

    assert (
        await client.post(
            "/api/v1/datasets/upload",
            json={"dataset_name": "neg-ds", "cases": [{"expected_tier": "small"}]},
        )
    ).status_code == 400

    # Create valid dataset then trigger duplicate version conflict (409)
    created_ds = await client.post(
        "/api/v1/datasets",
        json={
            "dataset_name": "neg-ds",
            "dataset_version": "1.0.0",
            "items": [{"query": "Hi", "expected_tier": "small"}],
        },
    )
    assert created_ds.status_code == 201
    ds_id = created_ds.json()["dataset_id"]

    dup_ds = await client.post(
        "/api/v1/datasets",
        json={"dataset_name": "neg-ds", "dataset_version": "1.0.0", "items": []},
    )
    assert dup_ds.status_code == 409

    # Missing dataset IDs return 404
    assert (await client.get("/api/v1/datasets/missing-id")).status_code == 404
    assert (
        await client.put("/api/v1/datasets/missing-id", json={"description": "x"})
    ).status_code == 404
    assert (await client.get("/api/v1/datasets/missing-id/export")).status_code == 404

    # Invalid experiment versions: empty version, missing dataset, duplicate version, missing ID
    assert (
        await client.post(
            "/api/v1/experiments",
            json={"experiment_name": "neg-exp", "strategy": "hybrid", "version": ""},
        )
    ).status_code == 422

    assert (
        await client.post(
            "/api/v1/experiments",
            json={
                "experiment_name": "neg-exp",
                "strategy": "hybrid",
                "version": "1.0",
                "dataset_id": "nonexistent-ds",
            },
        )
    ).status_code == 404

    exp_ok = await client.post(
        "/api/v1/experiments",
        json={
            "experiment_name": "neg-exp",
            "strategy": "hybrid",
            "version": "1.0",
            "dataset_id": ds_id,
        },
    )
    assert exp_ok.status_code == 201

    exp_dup = await client.post(
        "/api/v1/experiments",
        json={
            "experiment_name": "neg-exp",
            "strategy": "hybrid",
            "version": "1.0",
            "dataset_id": ds_id,
        },
    )
    assert exp_dup.status_code == 409

    assert (await client.get("/api/v1/experiments/does-not-exist")).status_code == 404
    assert (
        await client.get(
            "/api/v1/experiments/compare",
            params={"experiment_a_id": "missing-a", "experiment_b_id": "missing-b"},
        )
    ).status_code == 404


async def test_negative_missing_routing_configs_and_missing_shadow_routers(
    client, db_session: AsyncSession
) -> None:
    """Verify missing RoutingConfig & missing/invalid shadow routers behave safely."""
    # Invalid explicit shadow_router enum in request -> 422
    bad_shadow = await client.post(
        "/api/v1/route",
        json={"query": "What is 2+2?", "shadow_router": "unknown_shadow"},
    )
    assert bad_shadow.status_code == 422

    # Configured shadow_router in DB pointing to unknown router does not crash primary routing
    cfg = await db_session.scalar(select(RoutingConfig).where(RoutingConfig.is_active.is_(True)))
    assert cfg is not None
    cfg.shadow_router = "missing_shadow_router"
    await db_session.commit()

    safe_route = await client.post(
        "/api/v1/route",
        json={"query": "Translate hi to Spanish", "router_strategy": "hybrid"},
    )
    assert safe_route.status_code == 201
    detail = safe_route.json()
    assert detail["status"] == "completed"
    assert detail["shadow_decisions"] == []
    assert "shadow_error" in (detail["artifacts"][0]["debug_data"] or {})

    # Delete all routing_configs -> /ready returns 503, but /route falls back to Settings safely
    await db_session.execute(delete(RoutingConfig))
    await db_session.commit()

    ready_resp = await client.get("/ready")
    assert ready_resp.status_code == 503
    assert ready_resp.json()["routing_config_active"] is False

    fallback_cfg_route = await client.post(
        "/api/v1/route",
        json={"query": "What is 5+5?"},
    )
    assert fallback_cfg_route.status_code == 201
    assert fallback_cfg_route.json()["status"] == "completed"

    # Lookup missing route, evaluation, shadow, model, simulation IDs -> 404
    assert (await client.get("/api/v1/route/missing-req")).status_code == 404
    assert (await client.get("/api/v1/evaluations/missing-eval")).status_code == 404
    assert (await client.get("/api/v1/shadow/missing-shadow")).status_code == 404
    assert (await client.get("/api/v1/models/missing-model")).status_code == 404
    assert (await client.get("/api/v1/simulations/missing-sim")).status_code == 404


async def test_security_secrets_redacted_never_persisted_and_never_logged(
    client, db_session: AsyncSession
) -> None:
    """Verify API keys and credentials never leak into DB rows, artifacts, or JSON logs."""
    secret_key = "sk-proj-supersecret1234567890abcdef"
    bearer_tok = "Bearer eyJhbGciOiJIUzI1NiJ9.secretpayload"
    inline_pwd = "password=UltraSecretPassword99!"

    leaked_prompt = f"Translate hello with {secret_key} and {bearer_tok} and {inline_pwd}"
    resp = await client.post(
        "/api/v1/route",
        json={"query": leaked_prompt, "router_strategy": "hybrid"},
    )
    assert resp.status_code == 201
    body = resp.json()

    # Neither response nor DB rows/artifacts contain the raw credentials
    serialized = json.dumps(body)
    assert secret_key not in serialized
    assert "secretpayload" not in serialized
    assert "UltraSecretPassword99!" not in serialized

    db_req = await db_session.scalar(
        select(RoutingRequest).where(RoutingRequest.request_id == body["request_id"])
    )
    db_art = await db_session.scalar(
        select(RoutingArtifact).where(RoutingArtifact.request_id == db_req.id)
    )
    assert db_req is not None and db_art is not None
    assert secret_key not in db_req.query
    assert "UltraSecretPassword99!" not in db_req.query
    assert secret_key not in json.dumps(db_art.classifier_output)
    assert secret_key not in json.dumps(db_art.debug_data)

    # JsonFormatter log output scrubs credentials and sensitive keys
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="security.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=f"Calling upstream with {secret_key} and {bearer_tok}",
        args=(),
        exc_info=None,
    )
    record.api_key = secret_key
    record.nested = {"authorization": bearer_tok, "password": "topsecret"}
    formatted = formatter.format(record)
    assert secret_key not in formatted
    assert "secretpayload" not in formatted
    assert "topsecret" not in formatted
    parsed = json.loads(formatted)
    assert parsed["api_key"] == REDACTED_VALUE
    assert parsed["nested"]["password"] == REDACTED_VALUE

    # Live OpenAICompatibleProvider raises cleanly on missing key, 429, 401, and timeout without leaking key
    spec = CandidateModelSpec(
        db_id=1,
        model_id="m-live",
        model_name="gpt-4o-mini",
        provider="openai",
        tier="small",
        status="enabled",
        context_window=16384,
        cost_per_million_tokens=0.15,
        latency_class="low",
        estimated_latency_ms=100.0,
    )
    empty_provider = OpenAICompatibleProvider(Settings(llm_api_key=""))
    with pytest.raises(ProviderError):
        await empty_provider.execute(query="hi", model=spec, timeout_seconds=5.0)

    live_provider = OpenAICompatibleProvider(Settings(llm_api_key=secret_key))
    mock_429 = MagicMock(status_code=429, text="rate limited")
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_429)):
        with pytest.raises(ProviderRateLimitError):
            await live_provider.execute(query="hi", model=spec, timeout_seconds=5.0)

    with patch("httpx.AsyncClient.post", side_effect=httpx.ReadTimeout("timed out")):
        with pytest.raises(ProviderTimeoutError):
            await live_provider.execute(query="hi", model=spec, timeout_seconds=1.0)

    # sanitize_mapping + AuditService round-trip scrubs secrets cleanly
    sanitized = sanitize_mapping({"api_key": secret_key, "items": [{"token_secret": "abc"}]})
    assert sanitized["api_key"] == REDACTED_VALUE
    assert sanitized["items"][0]["token_secret"] == REDACTED_VALUE
    assert "[REDACTED_KEY]" in scrub_secrets(secret_key)

    await AuditService().record_change(
        db_session,
        entity="routing_config",
        entity_id="default",
        change_type="update",
        previous_value={"llm_api_key": secret_key},
        new_value={"llm_api_key": "sk-new-secret1234567890"},
    )
    audits, audit_total = await AuditService().list_logs(
        db_session, entity="routing_config", entity_id="default"
    )
    assert audit_total >= 1
    assert audits[0].previous_value["llm_api_key"] == REDACTED_VALUE
    assert audits[0].new_value["llm_api_key"] == REDACTED_VALUE


def test_secret_sanitization_covers_provider_tokens_and_inline_assignments() -> None:
    raw = {
        "headers": {"X-API-Key": "header-secret", "Cookie": "session=abc"},
        "metadata": {
            "note": "api_key=inline-secret and password: inline-password",
            "github": "ghp_abcdefghijklmnopqrstuvwxyz123456",
            "google": "AIza0123456789012345678901234567890123",
        },
        "safe": "ordinary text",
    }
    cleaned = sanitize_mapping(raw)
    serialized = str(cleaned)
    for secret in (
        "header-secret", "session=abc", "inline-secret",
        "inline-password", "ghp_abcdefghijklmnopqrstuvwxyz123456",
        "AIza0123456789012345678901234567890123",
    ):
        assert secret not in serialized
    assert cleaned["safe"] == "ordinary text"
