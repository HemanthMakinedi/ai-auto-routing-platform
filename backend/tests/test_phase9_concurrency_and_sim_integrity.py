"""Phase 9 concurrency (10 & 50 requests) and simulator export/reload/replay integrity tests."""

import asyncio
from pathlib import Path

import httpx
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_db, get_settings
from app.core.config import Settings
from app.db.base import Base
from app.db.seed import seed_initial_data
from app.main import create_app
from app.models.routing import RoutingRequest


async def _run_concurrent_routes(tmp_path: Path, count: int) -> list[dict]:
    """Execute `count` concurrent POST /api/v1/route requests with per-request DB sessions."""
    db_file = tmp_path / f"concurrent_{count}.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        provider_mode="mock",
    )
    engine = create_async_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _set_pragma(dbapi_connection, _record) -> None:
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=10000")
        cur.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as init_session:
        await seed_initial_data(init_session, settings)

    app = create_app()

    async def _override_get_db():
        async with session_factory() as req_session:
            yield req_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    queries = [
        ("Translate hello to Spanish", "rule_based"),
        ("Extract invoice_id and total into JSON.", "scoring"),
        ("Design a fault-tolerant distributed banking architecture.", "hybrid"),
    ]

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        tasks = [
            ac.post(
                "/api/v1/route",
                json={
                    "query": f"{queries[i % 3][0]} #{i}",
                    "router_strategy": queries[i % 3][1],
                },
            )
            for i in range(count)
        ]
        responses = await asyncio.gather(*tasks)

        for resp in responses:
            assert resp.status_code == 201

        overview_resp = await ac.get("/api/v1/analytics/overview")
        assert overview_resp.status_code == 200
        assert overview_resp.json()["total_requests"] == count

    async with session_factory() as verify_session:
        db_total = await verify_session.scalar(select(func.count(RoutingRequest.id)))
        assert db_total == count

    app.dependency_overrides.clear()
    await engine.dispose()
    return [r.json() for r in responses]


async def test_concurrency_10_requests(tmp_path: Path) -> None:
    """10 concurrent routing requests produce 10 unique persisted request IDs."""
    results = await _run_concurrent_routes(tmp_path, 10)
    req_ids = {r["request_id"] for r in results}
    assert len(req_ids) == 10
    assert all(r["status"] == "completed" for r in results)


async def test_concurrency_50_requests(tmp_path: Path) -> None:
    """50 concurrent routing requests produce 50 unique persisted request IDs without lock errors."""
    results = await _run_concurrent_routes(tmp_path, 50)
    req_ids = {r["request_id"] for r in results}
    assert len(req_ids) == 50
    assert all(r["status"] == "completed" for r in results)


async def test_simulator_integrity_export_reload_and_deterministic_replay(client) -> None:
    """Verify dataset export -> reload round-trip preserves deterministic offline simulation replay."""
    datasets = (await client.get("/api/v1/datasets")).json()
    assert len(datasets) >= 1
    orig_id = datasets[0]["dataset_id"]

    # 1. Export existing dataset
    export_resp = await client.get(f"/api/v1/datasets/{orig_id}/export")
    assert export_resp.status_code == 200
    exported = export_resp.json()
    assert len(exported["items"]) >= 1

    # 2. Reload exported cases into a new dataset version
    reload_resp = await client.post(
        "/api/v1/datasets/upload",
        json={
            "dataset_name": f"{exported['dataset_name']}-reloaded",
            "dataset_version": "1.0.0",
            "description": "Reloaded from portable export JSON",
            "cases": exported["items"],
        },
    )
    assert reload_resp.status_code == 201
    reloaded = reload_resp.json()
    assert reloaded["item_count"] == len(exported["items"])

    # 3. Deterministic replay: running with identical parameters on original & reloaded dataset matches 1:1
    sim_orig = (
        await client.post(
            "/api/v1/simulations/run",
            json={
                "strategy": "hybrid",
                "request_count": 100,
                "dataset_id": orig_id,
                "simulated_fault_rate": 0.0,
            },
        )
    ).json()

    sim_replay = (
        await client.post(
            "/api/v1/simulations/run",
            json={
                "strategy": "hybrid",
                "request_count": 100,
                "dataset_id": reloaded["dataset_id"],
                "simulated_fault_rate": 0.0,
            },
        )
    ).json()

    assert sim_orig["tier_distribution"] == sim_replay["tier_distribution"]
    assert sim_orig["estimated_cost"] == pytest.approx(sim_replay["estimated_cost"])
    assert sim_orig["baseline_large_cost"] == pytest.approx(sim_replay["baseline_large_cost"])
    assert sim_orig["estimated_savings"] == pytest.approx(sim_replay["estimated_savings"])
    assert sim_orig["estimated_latency_ms"] == pytest.approx(sim_replay["estimated_latency_ms"])
    assert sim_orig["estimated_quality_impact"] == pytest.approx(
        sim_replay["estimated_quality_impact"]
    )
    assert (
        sim_orig["trace_data"]["classification_outputs"]
        == sim_replay["trace_data"]["classification_outputs"]
    )
    assert (
        sim_orig["trace_data"]["routing_decisions"]
        == sim_replay["trace_data"]["routing_decisions"]
    )
    assert (
        sim_orig["trace_data"]["candidate_scores"]
        == sim_replay["trace_data"]["candidate_scores"]
    )
