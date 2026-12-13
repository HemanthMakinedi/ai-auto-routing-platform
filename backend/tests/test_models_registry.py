"""Phase 3 Model Registry CRUD, enable/disable, and audit trail tests."""

from sqlalchemy import select

from app.models.audit_log import AuditLog


async def test_model_registry_crud_enable_disable_and_audit(client, db_session) -> None:
    list_resp = await client.get("/api/v1/models")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 6

    # Filter by tier
    small_resp = await client.get("/api/v1/models", params={"tier": "small"})
    assert small_resp.status_code == 200
    assert small_resp.json()["total"] == 2

    # Create new model
    create_resp = await client.post(
        "/api/v1/models",
        json={
            "model_name": "custom-haiku-small",
            "provider": "mock-anthropic",
            "tier": "small",
            "status": "enabled",
            "context_window": 65536,
            "cost_per_million_tokens": 0.12,
            "latency_class": "low",
            "estimated_latency_ms": 80.0,
            "description": "Ultra-fast custom model",
            "actor": "platform_admin",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    model_id = created["model_id"]
    assert created["model_name"] == "custom-haiku-small"

    # Duplicate (provider, model_name) -> 409
    dup_resp = await client.post(
        "/api/v1/models",
        json={
            "model_name": "custom-haiku-small",
            "provider": "mock-anthropic",
            "tier": "small",
            "context_window": 65536,
            "cost_per_million_tokens": 0.12,
        },
    )
    assert dup_resp.status_code == 409

    # Update pricing and disable -> enable
    upd_resp = await client.put(
        f"/api/v1/models/{model_id}",
        json={"cost_per_million_tokens": 0.10, "description": "Discounted tier"},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["cost_per_million_tokens"] == 0.10

    dis_resp = await client.post(f"/api/v1/models/{model_id}/disable")
    assert dis_resp.status_code == 200
    assert dis_resp.json()["status"] == "disabled"

    en_resp = await client.post(f"/api/v1/models/{model_id}/enable")
    assert en_resp.status_code == 200
    assert en_resp.json()["status"] == "enabled"

    # Verify AuditLogs recorded
    audits = (
        await db_session.scalars(
            select(AuditLog).where(AuditLog.entity_id == model_id)
        )
    ).all()
    assert len(audits) == 4
    assert [a.change_type for a in audits] == [
        "created",
        "updated",
        "status_disabled",
        "status_enabled",
    ]
    assert (await client.get("/api/v1/models/unknown-id")).status_code == 404
