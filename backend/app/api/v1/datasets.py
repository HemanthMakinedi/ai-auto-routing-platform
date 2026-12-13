"""Routing benchmark dataset CRUD, upload, versioning, and export endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.benchmark import RoutingBenchmarkDataset
from app.schemas.phase6 import (
    DatasetCreateRequest,
    DatasetDetailResponse,
    DatasetExportResponse,
    DatasetItemResponse,
    DatasetSummaryResponse,
    DatasetUpdateRequest,
    DatasetUploadRequest,
)
from app.services.dataset_service import (
    DatasetNotFoundError,
    DatasetService,
    DatasetVersionConflictError,
    InvalidDatasetPayloadError,
)

router = APIRouter(prefix="/datasets", tags=["Benchmark Datasets"])


def _to_summary(ds: RoutingBenchmarkDataset) -> DatasetSummaryResponse:
    return DatasetSummaryResponse(
        id=ds.id,
        dataset_id=ds.dataset_id,
        dataset_name=ds.dataset_name,
        dataset_version=ds.dataset_version,
        description=ds.description,
        item_count=len(ds.items),
        created_at=ds.created_at,
        updated_at=ds.updated_at,
    )


def _to_detail(ds: RoutingBenchmarkDataset) -> DatasetDetailResponse:
    return DatasetDetailResponse(
        id=ds.id,
        dataset_id=ds.dataset_id,
        dataset_name=ds.dataset_name,
        dataset_version=ds.dataset_version,
        description=ds.description,
        item_count=len(ds.items),
        created_at=ds.created_at,
        updated_at=ds.updated_at,
        items=[DatasetItemResponse.model_validate(i) for i in ds.items],
    )


@router.get("", response_model=List[DatasetSummaryResponse])
async def list_datasets(
    dataset_name: Optional[str] = Query(default=None, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> List[DatasetSummaryResponse]:
    """List versioned routing benchmark datasets."""
    rows = await DatasetService().list_datasets(db, dataset_name=dataset_name)
    return [_to_summary(r) for r in rows]


@router.post("", response_model=DatasetDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_dataset(
    payload: DatasetCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> DatasetDetailResponse:
    """Create a versioned routing benchmark dataset."""
    try:
        ds = await DatasetService().create_dataset(db, payload)
    except DatasetVersionConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _to_detail(ds)


@router.post("/upload", response_model=DatasetDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    payload: DatasetUploadRequest,
    db: AsyncSession = Depends(get_db),
) -> DatasetDetailResponse:
    """Upload raw JSON routing test cases, auto-bumping version when omitted."""
    try:
        ds = await DatasetService().upload_dataset(db, payload)
    except InvalidDatasetPayloadError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DatasetVersionConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _to_detail(ds)


@router.get("/{dataset_id}", response_model=DatasetDetailResponse)
async def get_dataset(
    dataset_id: str,
    db: AsyncSession = Depends(get_db),
) -> DatasetDetailResponse:
    """Retrieve dataset metadata and items."""
    try:
        ds = await DatasetService().get_dataset(db, dataset_id)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_detail(ds)


@router.put("/{dataset_id}", response_model=DatasetDetailResponse)
async def update_dataset(
    dataset_id: str,
    payload: DatasetUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> DatasetDetailResponse:
    """Update dataset metadata/items or publish a new immutable dataset version."""
    try:
        ds = await DatasetService().update_dataset(db, dataset_id, payload)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DatasetVersionConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _to_detail(ds)


@router.get("/{dataset_id}/export", response_model=DatasetExportResponse)
async def export_dataset(
    dataset_id: str,
    db: AsyncSession = Depends(get_db),
) -> DatasetExportResponse:
    """Export dataset items in portable JSON format."""
    try:
        return await DatasetService().export_dataset(db, dataset_id)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
