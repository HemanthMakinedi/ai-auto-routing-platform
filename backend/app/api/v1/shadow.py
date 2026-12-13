"""Shadow Routing inspection and agreement analytics endpoints."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db
from app.models.routing import RoutingRequest, ShadowDecision
from app.schemas.phase6 import (
    PaginatedShadowResponse,
    ShadowAnalyticsResponse,
    ShadowDecisionResponse,
)

router = APIRouter(prefix="/shadow", tags=["Shadow Routing"])


def _serialize_shadow(row: ShadowDecision) -> ShadowDecisionResponse:
    return ShadowDecisionResponse(
        id=row.id,
        shadow_id=row.shadow_id,
        request_id_str=row.routing_request.request_id if row.routing_request else None,
        actual_router=row.actual_router,
        shadow_router=row.shadow_router,
        actual_decision=row.actual_decision,
        shadow_decision=row.shadow_decision,
        agreement=row.agreement,
        tier_difference=row.tier_difference,
        model_difference=row.model_difference,
        cost_delta=row.cost_delta,
        latency_delta=row.latency_delta,
        created_at=row.created_at,
    )


@router.get("/analytics", response_model=ShadowAnalyticsResponse)
async def get_shadow_analytics(
    actual_router: Optional[str] = Query(default=None, max_length=64),
    shadow_router: Optional[str] = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
) -> ShadowAnalyticsResponse:
    """Compute agreement rate, routing drift, tier/model differences, and cost/latency deltas."""
    stmt = select(ShadowDecision)
    if actual_router:
        stmt = stmt.where(ShadowDecision.actual_router == actual_router)
    if shadow_router:
        stmt = stmt.where(ShadowDecision.shadow_router == shadow_router)

    rows = list((await db.scalars(stmt)).all())
    total = len(rows)
    agreed = sum(1 for r in rows if r.agreement)
    disagreed = total - agreed
    tier_diffs = sum(1 for r in rows if r.tier_difference)
    model_diffs = sum(1 for r in rows if r.model_difference)

    pct = lambda c: round((c / total) * 100.0, 2) if total > 0 else 0.0
    avg_cost = round(sum(r.cost_delta for r in rows) / total, 8) if total > 0 else 0.0
    avg_lat = round(sum(r.latency_delta for r in rows) / total, 2) if total > 0 else 0.0

    return ShadowAnalyticsResponse(
        total_comparisons=total,
        exact_agreements=agreed,
        disagreements=disagreed,
        agreement_rate_percent=pct(agreed),
        disagreement_rate_percent=pct(disagreed),
        tier_difference_count=tier_diffs,
        tier_difference_rate_percent=pct(tier_diffs),
        model_difference_count=model_diffs,
        model_difference_rate_percent=pct(model_diffs),
        avg_cost_delta=avg_cost,
        avg_latency_delta_ms=avg_lat,
    )


@router.get("", response_model=PaginatedShadowResponse)
async def list_shadow_decisions(
    agreement: Optional[bool] = Query(default=None),
    tier_difference: Optional[bool] = Query(default=None),
    actual_router: Optional[str] = Query(default=None, max_length=64),
    shadow_router: Optional[str] = Query(default=None, max_length=64),
    request_id: Optional[str] = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedShadowResponse:
    """List shadow routing comparisons with filters and pagination."""
    conditions = []
    if agreement is not None:
        conditions.append(ShadowDecision.agreement == agreement)
    if tier_difference is not None:
        conditions.append(ShadowDecision.tier_difference == tier_difference)
    if actual_router:
        conditions.append(ShadowDecision.actual_router == actual_router)
    if shadow_router:
        conditions.append(ShadowDecision.shadow_router == shadow_router)

    count_stmt = select(func.count(ShadowDecision.id))
    query_stmt = select(ShadowDecision).options(selectinload(ShadowDecision.routing_request))
    if request_id:
        count_stmt = count_stmt.join(
            RoutingRequest, ShadowDecision.request_id == RoutingRequest.id
        )
        query_stmt = query_stmt.join(
            RoutingRequest, ShadowDecision.request_id == RoutingRequest.id
        )
        conditions.append(RoutingRequest.request_id == request_id)

    if conditions:
        count_stmt = count_stmt.where(*conditions)
        query_stmt = query_stmt.where(*conditions)

    total = int((await db.scalar(count_stmt)) or 0)
    rows = list(
        (
            await db.scalars(
                query_stmt.order_by(ShadowDecision.created_at.desc(), ShadowDecision.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    return PaginatedShadowResponse(
        items=[_serialize_shadow(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)) if total > 0 else 0,
    )


@router.get("/{shadow_id}", response_model=ShadowDecisionResponse)
async def get_shadow_decision(
    shadow_id: str,
    db: AsyncSession = Depends(get_db),
) -> ShadowDecisionResponse:
    """Retrieve a single shadow decision diff by shadow_id."""
    row = await db.scalar(
        select(ShadowDecision)
        .options(selectinload(ShadowDecision.routing_request))
        .where(ShadowDecision.shadow_id == shadow_id)
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ShadowDecision '{shadow_id}' not found.",
        )
    return _serialize_shadow(row)
