"""Routing Evaluation lookup and filtering endpoints."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db
from app.models.enums import RoutingEvaluationResult
from app.models.routing import RoutingEvaluation, RoutingRequest
from app.schemas.evaluation import (
    PaginatedRoutingEvaluationsResponse,
    RoutingEvaluationItem,
)

router = APIRouter(prefix="/evaluations", tags=["Routing Evaluations"])


def _serialize_eval(ev: RoutingEvaluation) -> RoutingEvaluationItem:
    return RoutingEvaluationItem(
        id=ev.id,
        evaluation_id=ev.evaluation_id,
        request_id_str=ev.routing_request.request_id if ev.routing_request else None,
        expected_tier=ev.expected_tier,
        selected_tier=ev.selected_tier,
        result=ev.result,
        quality_score=ev.quality_score,
        is_overrouting=ev.is_overrouting,
        is_underrouting=ev.is_underrouting,
        confidence_score=ev.confidence_score,
        explanation=ev.explanation,
        created_at=ev.created_at,
    )


@router.get("", response_model=PaginatedRoutingEvaluationsResponse)
async def list_evaluations(
    request_id: Optional[str] = Query(default=None, max_length=64),
    result: Optional[RoutingEvaluationResult] = Query(default=None),
    is_overrouting: Optional[bool] = Query(default=None),
    is_underrouting: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedRoutingEvaluationsResponse:
    """List routing evaluations filtered by request_id, result, overrouting, or underrouting."""
    conditions = []
    if result is not None:
        conditions.append(RoutingEvaluation.result == result.value)
    if is_overrouting is not None:
        conditions.append(RoutingEvaluation.is_overrouting == is_overrouting)
    if is_underrouting is not None:
        conditions.append(RoutingEvaluation.is_underrouting == is_underrouting)

    count_stmt = select(func.count(RoutingEvaluation.id))
    query_stmt = select(RoutingEvaluation).options(
        selectinload(RoutingEvaluation.routing_request)
    )
    if request_id:
        count_stmt = count_stmt.join(
            RoutingRequest, RoutingEvaluation.request_id == RoutingRequest.id
        )
        query_stmt = query_stmt.join(
            RoutingRequest, RoutingEvaluation.request_id == RoutingRequest.id
        )
        conditions.append(RoutingRequest.request_id == request_id)

    if conditions:
        count_stmt = count_stmt.where(*conditions)
        query_stmt = query_stmt.where(*conditions)

    total = int((await db.scalar(count_stmt)) or 0)
    rows = list(
        (
            await db.scalars(
                query_stmt.order_by(
                    RoutingEvaluation.created_at.desc(), RoutingEvaluation.id.desc()
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedRoutingEvaluationsResponse(
        items=[_serialize_eval(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{evaluation_id}", response_model=RoutingEvaluationItem)
async def get_evaluation(
    evaluation_id: str,
    db: AsyncSession = Depends(get_db),
) -> RoutingEvaluationItem:
    """Retrieve a single routing evaluation record by public evaluation_id."""
    ev = await db.scalar(
        select(RoutingEvaluation)
        .options(selectinload(RoutingEvaluation.routing_request))
        .where(RoutingEvaluation.evaluation_id == evaluation_id)
    )
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"RoutingEvaluation '{evaluation_id}' not found.",
        )
    return _serialize_eval(ev)
