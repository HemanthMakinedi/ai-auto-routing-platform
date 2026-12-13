"""Phase 2 health and readiness endpoint tests."""

import httpx
import pytest
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.main import create_app
from app.models.enums import ModelStatus
from app.models.model_registry import ModelsRegistry
from app.models.routing_config import RoutingConfig


async def test_health_endpoint_returns_ok(client: httpx.AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "AI Auto-Routing Platform"


async def test_readiness_endpoint_returns_ready_with_seeded_db(
    client: httpx.AsyncClient,
) -> None:
    resp = await client.get("/ready")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ready"
    assert data["database"] == "connected"
    assert data["routing_config_active"] is True
    assert data["enabled_models_count"] == 6
    assert data["tiers_available"] == ["large", "medium", "small"]


async def test_readiness_returns_503_when_no_models_or_config_active(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    await db_session.execute(
        update(ModelsRegistry).values(status=ModelStatus.DISABLED.value)
    )
    await db_session.commit()

    resp = await client.get("/ready")
    assert resp.status_code == 503
    assert resp.json()["status"] == "not_ready"

    await db_session.execute(update(ModelsRegistry).values(status=ModelStatus.ENABLED.value))
    await db_session.execute(delete(RoutingConfig))
    await db_session.commit()

    resp_no_cfg = await client.get("/ready")
    assert resp_no_cfg.status_code == 503
    assert resp_no_cfg.json()["routing_config_active"] is False


async def test_readiness_returns_503_on_database_error() -> None:
    app = create_app()

    class _BrokenSession:
        async def execute(self, *_args, **_kwargs):
            raise RuntimeError("DB unreachable")

    async def _broken_get_db():
        yield _BrokenSession()

    app.dependency_overrides[get_db] = _broken_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.get("/ready")
    assert resp.status_code == 503
    assert resp.json()["database"] == "disconnected"
    _ = pytest
