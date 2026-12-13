"""Model Registry CRUD & enable/disable endpoints."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.enums import ModelStatus, ModelTier
from app.schemas.model_registry import (
    ModelCreateRequest,
    ModelResponse,
    ModelUpdateRequest,
    PaginatedModelsResponse,
)
from app.services.model_registry_service import (
    ModelConflictError,
    ModelNotFoundError,
    ModelRegistryService,
)

router = APIRouter(prefix="/models", tags=["Model Registry"])


@router.get("", response_model=PaginatedModelsResponse)
async def list_models(
    tier: Optional[ModelTier] = Query(default=None),
    status_filter: Optional[ModelStatus] = Query(default=None, alias="status"),
    provider: Optional[str] = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedModelsResponse:
    """List dynamically configured models filtered by tier, status, or provider."""
    items, total = await ModelRegistryService().list_models(
        db,
        tier=tier.value if tier else None,
        status=status_filter.value if status_filter else None,
        provider=provider,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedModelsResponse(
        items=[ModelResponse.model_validate(m) for m in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("", response_model=ModelResponse, status_code=status.HTTP_201_CREATED)
async def create_model(
    payload: ModelCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> ModelResponse:
    """Register a new LLM model in the dynamic registry."""
    try:
        model = await ModelRegistryService().create_model(db, payload)
    except ModelConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return ModelResponse.model_validate(model)


@router.get("/{model_id}", response_model=ModelResponse)
async def get_model(
    model_id: str,
    db: AsyncSession = Depends(get_db),
) -> ModelResponse:
    """Retrieve a single registered model."""
    try:
        model = await ModelRegistryService().get_model(db, model_id)
    except ModelNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ModelResponse.model_validate(model)


@router.put("/{model_id}", response_model=ModelResponse)
async def update_model(
    model_id: str,
    payload: ModelUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> ModelResponse:
    """Update model attributes, pricing, latency profile, or status."""
    try:
        model = await ModelRegistryService().update_model(db, model_id, payload)
    except ModelNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ModelResponse.model_validate(model)


@router.post("/{model_id}/enable", response_model=ModelResponse)
async def enable_model(
    model_id: str,
    actor: str = Query(default="admin", max_length=128),
    db: AsyncSession = Depends(get_db),
) -> ModelResponse:
    """Enable a registered model for routing."""
    try:
        model = await ModelRegistryService().set_status(
            db, model_id, status=ModelStatus.ENABLED, actor=actor
        )
    except ModelNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ModelResponse.model_validate(model)


@router.post("/{model_id}/disable", response_model=ModelResponse)
async def disable_model(
    model_id: str,
    actor: str = Query(default="admin", max_length=128),
    db: AsyncSession = Depends(get_db),
) -> ModelResponse:
    """Disable a registered model from routing selection."""
    try:
        model = await ModelRegistryService().set_status(
            db, model_id, status=ModelStatus.DISABLED, actor=actor
        )
    except ModelNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ModelResponse.model_validate(model)
