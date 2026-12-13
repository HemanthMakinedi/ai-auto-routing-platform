"""Routing API endpoints (`POST /api/v1/route`, `GET /api/v1/route`, `GET /api/v1/route/{id}`)."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Settings, get_db, get_settings
from app.models.enums import ModelTier, RouterStrategy, RoutingStatus
from app.routing.base import NoEligibleModelError
from app.schemas.evaluation import RoutingEvaluationItem
from app.schemas.phase6 import FallbackEventResponse, ShadowDecisionResponse
from app.schemas.routing import (
    PaginatedRoutingRequestsResponse,
    RouteQueryRequest,
    RoutingArtifactResponse,
    RoutingDecisionResponse,
    RoutingRequestDetailResponse,
    RoutingRequestSummaryResponse,
)
from app.services.routing_service import RoutingNotFoundError, RoutingOrchestratorService

router = APIRouter(prefix="/route", tags=["Routing"])


@router.post("", response_model=RoutingRequestDetailResponse, status_code=status.HTTP_201_CREATED)
async def route_query(
    payload: RouteQueryRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RoutingRequestDetailResponse:
    """Classify, route, execute, and persist decisions + artifacts for a user query."""
    try:
        req = await RoutingOrchestratorService(settings=settings).route_query(db, payload)
    except NoEligibleModelError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return RoutingRequestDetailResponse(
        id=req.id,
        request_id=req.request_id,
        query=req.query,
        feature_values=req.feature_values,
        complexity_score=req.complexity_score,
        classification=req.classification,
        confidence=req.confidence,
        classification_reason=req.classification_reason,
        router_strategy=req.router_strategy,
        selected_tier=req.selected_tier,
        selected_model=req.selected_model,
        input_tokens=req.input_tokens,
        output_tokens=req.output_tokens,
        latency=req.latency,
        cost=req.cost,
        cost_if_small=req.cost_if_small,
        cost_if_medium=req.cost_if_medium,
        cost_if_large=req.cost_if_large,
        cost_savings=req.cost_savings,
        cost_lost=req.cost_lost,
        cost_efficiency=req.cost_efficiency,
        fallback_used=req.fallback_used,
        status=req.status,
        response_text=req.response_text,
        trace_steps=req.trace_steps,
        created_at=req.created_at,
        decisions=[RoutingDecisionResponse.model_validate(d) for d in req.decisions],
        evaluations=[
            RoutingEvaluationItem(
                id=e.id,
                evaluation_id=e.evaluation_id,
                request_id_str=req.request_id,
                expected_tier=e.expected_tier,
                selected_tier=e.selected_tier,
                result=e.result,
                quality_score=e.quality_score,
                is_overrouting=e.is_overrouting,
                is_underrouting=e.is_underrouting,
                confidence_score=e.confidence_score,
                explanation=e.explanation,
                created_at=e.created_at,
            )
            for e in req.evaluations
        ],
        shadow_decisions=[
            ShadowDecisionResponse(
                id=s.id,
                shadow_id=s.shadow_id,
                request_id_str=req.request_id,
                actual_router=s.actual_router,
                shadow_router=s.shadow_router,
                actual_decision=s.actual_decision,
                shadow_decision=s.shadow_decision,
                agreement=s.agreement,
                tier_difference=s.tier_difference,
                model_difference=s.model_difference,
                cost_delta=s.cost_delta,
                latency_delta=s.latency_delta,
                created_at=s.created_at,
            )
            for s in req.shadow_decisions
        ],
        fallback_events=[
            FallbackEventResponse(
                id=f.id,
                event_id=f.event_id,
                request_id_str=req.request_id,
                trigger_type=f.trigger_type,
                action_taken=f.action_taken,
                outcome=f.outcome,
                reason=f.reason,
                original_model=f.original_model,
                fallback_model=f.fallback_model,
                recovery_success=f.recovery_success,
                recovery_latency=f.recovery_latency,
                created_at=f.created_at,
            )
            for f in req.fallback_events
        ],
        artifacts=[RoutingArtifactResponse.model_validate(a) for a in req.artifacts],
    )


@router.get("", response_model=PaginatedRoutingRequestsResponse)
async def list_routed_requests(
    router_strategy: Optional[RouterStrategy] = Query(default=None),
    selected_tier: Optional[ModelTier] = Query(default=None),
    status_filter: Optional[RoutingStatus] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedRoutingRequestsResponse:
    """List and filter routed requests with pagination."""
    items, total = await RoutingOrchestratorService().list_routes(
        db,
        router_strategy=router_strategy.value if router_strategy else None,
        selected_tier=selected_tier.value if selected_tier else None,
        status=status_filter.value if status_filter else None,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedRoutingRequestsResponse(
        items=[RoutingRequestSummaryResponse.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{request_id}", response_model=RoutingRequestDetailResponse)
async def get_routed_request(
    request_id: str,
    db: AsyncSession = Depends(get_db),
) -> RoutingRequestDetailResponse:
    """Retrieve complete routing decision, cost savings, trace steps, and artifacts for a request."""
    try:
        req = await RoutingOrchestratorService().get_route_detail(db, request_id)
    except RoutingNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return RoutingRequestDetailResponse(
        id=req.id,
        request_id=req.request_id,
        query=req.query,
        feature_values=req.feature_values,
        complexity_score=req.complexity_score,
        classification=req.classification,
        confidence=req.confidence,
        classification_reason=req.classification_reason,
        router_strategy=req.router_strategy,
        selected_tier=req.selected_tier,
        selected_model=req.selected_model,
        input_tokens=req.input_tokens,
        output_tokens=req.output_tokens,
        latency=req.latency,
        cost=req.cost,
        cost_if_small=req.cost_if_small,
        cost_if_medium=req.cost_if_medium,
        cost_if_large=req.cost_if_large,
        cost_savings=req.cost_savings,
        cost_lost=req.cost_lost,
        cost_efficiency=req.cost_efficiency,
        fallback_used=req.fallback_used,
        status=req.status,
        response_text=req.response_text,
        trace_steps=req.trace_steps,
        created_at=req.created_at,
        decisions=[RoutingDecisionResponse.model_validate(d) for d in req.decisions],
        evaluations=[
            RoutingEvaluationItem(
                id=e.id,
                evaluation_id=e.evaluation_id,
                request_id_str=req.request_id,
                expected_tier=e.expected_tier,
                selected_tier=e.selected_tier,
                result=e.result,
                quality_score=e.quality_score,
                is_overrouting=e.is_overrouting,
                is_underrouting=e.is_underrouting,
                confidence_score=e.confidence_score,
                explanation=e.explanation,
                created_at=e.created_at,
            )
            for e in req.evaluations
        ],
        shadow_decisions=[
            ShadowDecisionResponse(
                id=s.id,
                shadow_id=s.shadow_id,
                request_id_str=req.request_id,
                actual_router=s.actual_router,
                shadow_router=s.shadow_router,
                actual_decision=s.actual_decision,
                shadow_decision=s.shadow_decision,
                agreement=s.agreement,
                tier_difference=s.tier_difference,
                model_difference=s.model_difference,
                cost_delta=s.cost_delta,
                latency_delta=s.latency_delta,
                created_at=s.created_at,
            )
            for s in req.shadow_decisions
        ],
        fallback_events=[
            FallbackEventResponse(
                id=f.id,
                event_id=f.event_id,
                request_id_str=req.request_id,
                trigger_type=f.trigger_type,
                action_taken=f.action_taken,
                outcome=f.outcome,
                reason=f.reason,
                original_model=f.original_model,
                fallback_model=f.fallback_model,
                recovery_success=f.recovery_success,
                recovery_latency=f.recovery_latency,
                created_at=f.created_at,
            )
            for f in req.fallback_events
        ],
        artifacts=[RoutingArtifactResponse.model_validate(a) for a in req.artifacts],
    )
