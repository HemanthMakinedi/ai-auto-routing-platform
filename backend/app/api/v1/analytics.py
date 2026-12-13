"""Routing, Cost Optimization, Performance, and Snapshot Analytics API endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.enums import RouterStrategy
from app.schemas.analytics import (
    AnalyticsSnapshotCreateRequest,
    AnalyticsSnapshotResponse,
    CostAnalyticsResponse,
    OverviewAnalyticsResponse,
    PerformanceAnalyticsResponse,
    RoutingQualityAnalyticsResponse,
)
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview", response_model=OverviewAnalyticsResponse)
async def get_overview_analytics(
    router_strategy: Optional[RouterStrategy] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> OverviewAnalyticsResponse:
    """Return high-level routing, cost savings, and latency KPIs."""
    data = await AnalyticsService().get_overview_analytics(
        db, router_strategy=router_strategy.value if router_strategy else None
    )
    return OverviewAnalyticsResponse(**data)


@router.get("/cost", response_model=CostAnalyticsResponse)
async def get_cost_analytics(
    router_strategy: Optional[RouterStrategy] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> CostAnalyticsResponse:
    """Return separated actual_cost, potential_cost, cost_savings, and cost_lost breakdowns."""
    data = await AnalyticsService().get_cost_analytics(
        db, router_strategy=router_strategy.value if router_strategy else None
    )
    return CostAnalyticsResponse(**data)


@router.get("/performance", response_model=PerformanceAnalyticsResponse)
async def get_performance_analytics(
    router_strategy: Optional[RouterStrategy] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> PerformanceAnalyticsResponse:
    """Return P50/P95/P99 latency metrics and fallback/timeout/error rates."""
    data = await AnalyticsService().get_performance_analytics(
        db, router_strategy=router_strategy.value if router_strategy else None
    )
    return PerformanceAnalyticsResponse(**data)


@router.get("/routing", response_model=RoutingQualityAnalyticsResponse)
async def get_routing_analytics(
    router_strategy: Optional[RouterStrategy] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> RoutingQualityAnalyticsResponse:
    """Return routing accuracy, acceptable/incorrect rates, overrouting, underrouting, and quality score."""
    data = await AnalyticsService().get_routing_analytics(
        db, router_strategy=router_strategy.value if router_strategy else None
    )
    return RoutingQualityAnalyticsResponse(**data)


@router.post(
    "/snapshots",
    response_model=AnalyticsSnapshotResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_analytics_snapshot(
    payload: AnalyticsSnapshotCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> AnalyticsSnapshotResponse:
    """Compute and persist a point-in-time snapshot for routing, cost, or performance analytics."""
    snap = await AnalyticsService().create_snapshot(
        db, snapshot_type=payload.snapshot_type, scope_key=payload.scope_key
    )
    return AnalyticsSnapshotResponse.model_validate(snap)


@router.get("/snapshots", response_model=List[AnalyticsSnapshotResponse])
async def list_analytics_snapshots(
    snapshot_type: Optional[str] = Query(default=None, max_length=32),
    scope_key: Optional[str] = Query(default=None, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> List[AnalyticsSnapshotResponse]:
    """List persisted analytics snapshots newest-first."""
    rows = await AnalyticsService().list_snapshots(
        db, snapshot_type=snapshot_type, scope_key=scope_key
    )
    return [AnalyticsSnapshotResponse.model_validate(r) for r in rows]
