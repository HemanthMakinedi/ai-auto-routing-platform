"""Fallback Engine telemetry and recovery event endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db
from app.models.enums import FallbackOutcome, FallbackTrigger
from app.models.routing import FallbackEvent
from app.schemas.phase6 import FallbackAnalyticsResponse, FallbackEventResponse

router = APIRouter(prefix="/fallbacks", tags=["Fallback Engine"])


@router.get("", response_model=FallbackAnalyticsResponse)
async def get_fallback_analytics(
    trigger_type: Optional[FallbackTrigger] = Query(default=None),
    outcome: Optional[FallbackOutcome] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> FallbackAnalyticsResponse:
    """List fallback events and compute recovery outcome distribution & latency."""
    stmt = select(FallbackEvent).options(selectinload(FallbackEvent.routing_request))
    if trigger_type is not None:
        stmt = stmt.where(FallbackEvent.trigger_type == trigger_type.value)
    if outcome is not None:
        stmt = stmt.where(FallbackEvent.outcome == outcome.value)

    rows = list(
        (
            await db.scalars(
                stmt.order_by(FallbackEvent.created_at.desc(), FallbackEvent.id.desc())
            )
        ).all()
    )
    total = len(rows)
    recovered = sum(1 for r in rows if r.outcome == FallbackOutcome.RECOVERED.value)
    partial = sum(
        1 for r in rows if r.outcome == FallbackOutcome.PARTIALLY_RECOVERED.value
    )
    failed = sum(1 for r in rows if r.outcome == FallbackOutcome.FAILED.value)
    succeeded = sum(1 for r in rows if r.recovery_success)

    by_trigger: dict[str, int] = {}
    by_action: dict[str, int] = {}
    for r in rows:
        by_trigger[r.trigger_type] = by_trigger.get(r.trigger_type, 0) + 1
        by_action[r.action_taken] = by_action.get(r.action_taken, 0) + 1

    return FallbackAnalyticsResponse(
        total_events=total,
        recovered_count=recovered,
        partially_recovered_count=partial,
        failed_count=failed,
        recovery_success_rate_percent=(
            round((succeeded / total) * 100.0, 2) if total > 0 else 0.0
        ),
        avg_recovery_latency_ms=(
            round(sum(r.recovery_latency for r in rows) / total, 2) if total > 0 else 0.0
        ),
        by_trigger=by_trigger,
        by_action=by_action,
        events=[
            FallbackEventResponse(
                id=r.id,
                event_id=r.event_id,
                request_id_str=r.routing_request.request_id if r.routing_request else None,
                trigger_type=r.trigger_type,
                action_taken=r.action_taken,
                outcome=r.outcome,
                reason=r.reason,
                original_model=r.original_model,
                fallback_model=r.fallback_model,
                recovery_success=r.recovery_success,
                recovery_latency=r.recovery_latency,
                created_at=r.created_at,
            )
            for r in rows
        ],
    )
