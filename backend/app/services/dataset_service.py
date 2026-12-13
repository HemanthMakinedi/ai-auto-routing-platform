"""Versioned routing benchmark dataset management, upload, export, and audit service."""

import re
import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import scrub_secrets
from app.db.base import utc_now
from app.models.benchmark import RoutingBenchmarkDataset, RoutingBenchmarkItem
from app.models.enums import ComplexityTier, ModelTier
from app.schemas.phase6 import (
    DatasetCreateRequest,
    DatasetExportResponse,
    DatasetItemInput,
    DatasetUpdateRequest,
    DatasetUploadRequest,
)
from app.services.audit_service import AuditService

_TIER_TO_COMPLEXITY: dict[str, ComplexityTier] = {
    ModelTier.SMALL.value: ComplexityTier.SIMPLE,
    ModelTier.MEDIUM.value: ComplexityTier.MEDIUM,
    ModelTier.LARGE.value: ComplexityTier.COMPLEX,
}


class DatasetNotFoundError(Exception):
    """Raised when a routing benchmark dataset cannot be located."""


class DatasetVersionConflictError(Exception):
    """Raised when a (dataset_name, dataset_version) tuple already exists."""


class InvalidDatasetPayloadError(Exception):
    """Raised when uploaded JSON dataset cases are malformed."""


def _bump_semver(version: str) -> str:
    match = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", version.strip())
    if match:
        prefix = "v" if version.strip().startswith("v") else ""
        return f"{prefix}{int(match.group(1))}.{int(match.group(2))}.{int(match.group(3)) + 1}"
    return f"{version}.1"


class DatasetService:
    """Manages CRUD, upload, export, and immutable versioning for routing benchmark datasets."""

    def __init__(self, audit_service: Optional[AuditService] = None) -> None:
        self._audit = audit_service or AuditService()

    async def create_dataset(
        self,
        session: AsyncSession,
        payload: DatasetCreateRequest,
    ) -> RoutingBenchmarkDataset:
        """Register a versioned routing benchmark dataset."""
        existing = await session.scalar(
            select(RoutingBenchmarkDataset).where(
                RoutingBenchmarkDataset.dataset_name == payload.dataset_name,
                RoutingBenchmarkDataset.dataset_version == payload.dataset_version,
            )
        )
        if existing is not None:
            raise DatasetVersionConflictError(
                f"Dataset '{payload.dataset_name}' version '{payload.dataset_version}' already exists."
            )

        ds = RoutingBenchmarkDataset(
            dataset_id=str(uuid.uuid4()),
            dataset_name=payload.dataset_name,
            dataset_version=payload.dataset_version,
            description=payload.description,
        )
        session.add(ds)
        await session.flush()

        for item in payload.items:
            session.add(self._build_item(ds.id, item))

        await self._audit.record_change(
            session,
            entity="dataset",
            entity_id=ds.dataset_id,
            change_type="created",
            actor=payload.actor,
            new_value={
                "dataset_name": ds.dataset_name,
                "dataset_version": ds.dataset_version,
                "item_count": len(payload.items),
            },
            commit=False,
        )
        await session.commit()
        return await self.get_dataset(session, ds.dataset_id)

    async def upload_dataset(
        self,
        session: AsyncSession,
        payload: DatasetUploadRequest,
    ) -> RoutingBenchmarkDataset:
        """Import raw JSON cases, auto-incrementing patch version when omitted."""
        normalized: list[DatasetItemInput] = []
        for idx, raw in enumerate(payload.cases):
            query = raw.get("query") or raw.get("prompt")
            if not isinstance(query, str) or not query.strip():
                raise InvalidDatasetPayloadError(
                    f"Case index {idx} is missing a non-empty 'query' field."
                )
            exp_tier_raw = str(raw.get("expected_tier", "")).lower().strip()
            if exp_tier_raw not in {t.value for t in ModelTier}:
                raise InvalidDatasetPayloadError(
                    f"Case index {idx} has invalid expected_tier '{exp_tier_raw}'."
                )
            exp_tier = ModelTier(exp_tier_raw)
            exp_comp_raw = raw.get("expected_complexity")
            exp_comp = (
                ComplexityTier(str(exp_comp_raw).lower())
                if exp_comp_raw
                else _TIER_TO_COMPLEXITY[exp_tier.value]
            )
            normalized.append(
                DatasetItemInput(
                    query=query.strip(),
                    expected_tier=exp_tier,
                    expected_complexity=exp_comp,
                    reason=raw.get("reason"),
                )
            )

        version = payload.dataset_version
        if not version:
            latest = await session.scalar(
                select(RoutingBenchmarkDataset)
                .where(RoutingBenchmarkDataset.dataset_name == payload.dataset_name)
                .order_by(
                    RoutingBenchmarkDataset.created_at.desc(),
                    RoutingBenchmarkDataset.id.desc(),
                )
            )
            version = _bump_semver(latest.dataset_version) if latest else "1.0.0"

        return await self.create_dataset(
            session,
            DatasetCreateRequest(
                dataset_name=payload.dataset_name,
                dataset_version=version,
                description=payload.description,
                items=normalized,
                actor=payload.actor,
            ),
        )

    async def update_dataset(
        self,
        session: AsyncSession,
        dataset_id: str,
        payload: DatasetUpdateRequest,
    ) -> RoutingBenchmarkDataset:
        """Update dataset metadata/items or publish a new immutable version if version changes."""
        current = await self.get_dataset(session, dataset_id)
        if payload.dataset_version and payload.dataset_version != current.dataset_version:
            items = (
                payload.items
                if payload.items is not None
                else [
                    DatasetItemInput(
                        query=i.query,
                        expected_tier=ModelTier(i.expected_tier),
                        expected_complexity=ComplexityTier(i.expected_complexity),
                        reason=i.reason,
                    )
                    for i in current.items
                ]
            )
            return await self.create_dataset(
                session,
                DatasetCreateRequest(
                    dataset_name=current.dataset_name,
                    dataset_version=payload.dataset_version,
                    description=(
                        payload.description
                        if payload.description is not None
                        else current.description
                    ),
                    items=items,
                    actor=payload.actor,
                ),
            )

        prev = {"description": current.description, "item_count": len(current.items)}
        if payload.description is not None:
            current.description = payload.description
        if payload.items is not None:
            current.items.clear()
            await session.flush()
            for item in payload.items:
                current.items.append(self._build_item(current.id, item))

        await self._audit.record_change(
            session,
            entity="dataset",
            entity_id=current.dataset_id,
            change_type="updated",
            actor=payload.actor,
            previous_value=prev,
            new_value={
                "description": current.description,
                "item_count": len(payload.items) if payload.items is not None else len(current.items),
            },
            commit=False,
        )
        await session.commit()
        return await self.get_dataset(session, current.dataset_id)

    async def list_datasets(
        self,
        session: AsyncSession,
        *,
        dataset_name: Optional[str] = None,
    ) -> list[RoutingBenchmarkDataset]:
        """List routing benchmark datasets newest-first."""
        stmt = select(RoutingBenchmarkDataset).options(
            selectinload(RoutingBenchmarkDataset.items)
        )
        if dataset_name:
            stmt = stmt.where(RoutingBenchmarkDataset.dataset_name == dataset_name)
        stmt = stmt.order_by(
            RoutingBenchmarkDataset.created_at.desc(), RoutingBenchmarkDataset.id.desc()
        )
        return list((await session.scalars(stmt.execution_options(populate_existing=True))).all())

    async def get_dataset(
        self,
        session: AsyncSession,
        dataset_id: str,
    ) -> RoutingBenchmarkDataset:
        """Retrieve a single dataset version and its items."""
        row = await session.scalar(
            select(RoutingBenchmarkDataset)
            .options(selectinload(RoutingBenchmarkDataset.items))
            .where(RoutingBenchmarkDataset.dataset_id == dataset_id)
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise DatasetNotFoundError(f"Dataset '{dataset_id}' not found.")
        return row

    async def export_dataset(
        self,
        session: AsyncSession,
        dataset_id: str,
    ) -> DatasetExportResponse:
        """Export dataset version as portable JSON."""
        ds = await self.get_dataset(session, dataset_id)
        return DatasetExportResponse(
            dataset_id=ds.dataset_id,
            dataset_name=ds.dataset_name,
            dataset_version=ds.dataset_version,
            description=ds.description,
            exported_at=utc_now(),
            items=[
                DatasetItemInput(
                    query=item.query,
                    expected_tier=ModelTier(item.expected_tier),
                    expected_complexity=ComplexityTier(item.expected_complexity),
                    reason=item.reason,
                )
                for item in ds.items
            ],
        )

    @staticmethod
    def _build_item(dataset_db_id: int, item: DatasetItemInput) -> RoutingBenchmarkItem:
        comp = item.expected_complexity or _TIER_TO_COMPLEXITY[item.expected_tier.value]
        return RoutingBenchmarkItem(
            item_id=str(uuid.uuid4()),
            dataset_id=dataset_db_id,
            query=scrub_secrets(item.query),
            expected_tier=item.expected_tier.value,
            expected_complexity=comp.value,
            reason=scrub_secrets(item.reason) if item.reason else None,
        )
