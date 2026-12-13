"""Complexity classification and classification benchmark API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.classification import (
    ClassificationBenchmarkRequest,
    ClassificationBenchmarkResponse,
    ClassifyQueryRequest,
    ClassifyQueryResponse,
)
from app.services.classification_service import (
    ClassificationDatasetNotFoundError,
    ClassificationEmptyBenchmarkError,
    ClassificationService,
)

router = APIRouter(prefix="/classify", tags=["Classification"])


@router.post("", response_model=ClassifyQueryResponse)
async def classify_query(payload: ClassifyQueryRequest) -> ClassifyQueryResponse:
    """Analyze query complexity, feature snapshots, feature contributions, and explanation."""
    return ClassificationService().classify_query(payload.query)


@router.post("/benchmark", response_model=ClassificationBenchmarkResponse)
async def run_classification_benchmark(
    payload: ClassificationBenchmarkRequest,
    db: AsyncSession = Depends(get_db),
) -> ClassificationBenchmarkResponse:
    """Benchmark classifier accuracy against a stored RoutingBenchmarkDataset or inline cases."""
    try:
        return await ClassificationService().run_benchmark(db, payload)
    except ClassificationDatasetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ClassificationEmptyBenchmarkError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
