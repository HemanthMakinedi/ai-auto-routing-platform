"""Routing Experiment execution, listing, and A/B comparison endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.routing.base import NoEligibleModelError
from app.schemas.phase6 import (
    ExperimentComparisonResponse,
    ExperimentCreateRequest,
    ExperimentResponse,
)
from app.services.experiment_service import (
    ExperimentConflictError,
    ExperimentNotFoundError,
    ExperimentService,
)

router = APIRouter(prefix="/experiments", tags=["Experiments"])


@router.post("", response_model=ExperimentResponse, status_code=status.HTTP_201_CREATED)
async def run_experiment(
    payload: ExperimentCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    """Create and execute a versioned strategy experiment against a benchmark dataset."""
    try:
        exp = await ExperimentService().run_experiment(db, payload)
    except ExperimentConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ExperimentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except NoEligibleModelError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    return ExperimentResponse.model_validate(exp)


@router.get("", response_model=List[ExperimentResponse])
async def list_experiments(
    db: AsyncSession = Depends(get_db),
) -> List[ExperimentResponse]:
    """List routing experiments and computed benchmark results."""
    rows = await ExperimentService().list_experiments(db)
    return [ExperimentResponse.model_validate(r) for r in rows]


@router.get("/compare", response_model=ExperimentComparisonResponse)
async def compare_experiments(
    experiment_a_id: str = Query(..., min_length=1, max_length=64),
    experiment_b_id: str = Query(..., min_length=1, max_length=64),
    db: AsyncSession = Depends(get_db),
) -> ExperimentComparisonResponse:
    """Compare Experiment A vs Experiment B across accuracy, cost, latency, quality, and fallback deltas."""
    try:
        return await ExperimentService().compare_experiments(
            db, experiment_a_id=experiment_a_id, experiment_b_id=experiment_b_id
        )
    except ExperimentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{experiment_id}", response_model=ExperimentResponse)
async def get_experiment(
    experiment_id: str,
    db: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    """Retrieve a single routing experiment and its results."""
    try:
        exp = await ExperimentService().get_experiment(db, experiment_id)
    except ExperimentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ExperimentResponse.model_validate(exp)
