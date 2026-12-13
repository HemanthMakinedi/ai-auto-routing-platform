"""Dynamic Model Registry management service with immutable audit trail."""

import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import ModelStatus
from app.models.model_registry import ModelsRegistry
from app.schemas.model_registry import ModelCreateRequest, ModelUpdateRequest
from app.services.audit_service import AuditService


class ModelNotFoundError(Exception):
    """Raised when a model cannot be located in the registry."""


class ModelConflictError(Exception):
    """Raised when registering a duplicate (provider, model_name) pair."""


class ModelRegistryService:
    """Manages CRUD and enable/disable lifecycle for routable LLM models."""

    def __init__(self, audit_service: Optional[AuditService] = None) -> None:
        self._audit = audit_service or AuditService()

    async def create_model(
        self,
        session: AsyncSession,
        payload: ModelCreateRequest,
    ) -> ModelsRegistry:
        """Create a new model in the registry and record an audit log entry."""
        existing = await session.scalar(
            select(ModelsRegistry).where(
                ModelsRegistry.provider == payload.provider.strip(),
                ModelsRegistry.model_name == payload.model_name.strip(),
            )
        )
        if existing is not None:
            raise ModelConflictError(
                f"Model '{payload.provider}/{payload.model_name}' already exists."
            )

        model = ModelsRegistry(
            model_id=str(uuid.uuid4()),
            model_name=payload.model_name.strip(),
            provider=payload.provider.strip(),
            tier=payload.tier.value,
            status=payload.status.value,
            context_window=payload.context_window,
            cost_per_million_tokens=payload.cost_per_million_tokens,
            latency_class=payload.latency_class.value,
            estimated_latency_ms=payload.estimated_latency_ms,
            description=payload.description,
        )
        session.add(model)
        await session.flush()

        await self._audit.record_change(
            session,
            entity="model_registry",
            entity_id=model.model_id,
            change_type="created",
            actor=payload.actor,
            new_value=self._snapshot(model),
            commit=False,
        )
        await session.commit()
        await session.refresh(model)
        return model

    async def list_models(
        self,
        session: AsyncSession,
        *,
        tier: Optional[str] = None,
        status: Optional[str] = None,
        provider: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[ModelsRegistry], int]:
        """List registered models with optional tier, status, and provider filters."""
        conditions = []
        if tier:
            conditions.append(ModelsRegistry.tier == tier)
        if status:
            conditions.append(ModelsRegistry.status == status)
        if provider:
            conditions.append(ModelsRegistry.provider == provider)

        count_stmt = select(func.count(ModelsRegistry.id))
        query_stmt = select(ModelsRegistry)
        if conditions:
            count_stmt = count_stmt.where(*conditions)
            query_stmt = query_stmt.where(*conditions)

        total = int((await session.scalar(count_stmt)) or 0)
        items = list(
            (
                await session.scalars(
                    query_stmt.order_by(
                        ModelsRegistry.cost_per_million_tokens.asc(),
                        ModelsRegistry.id.asc(),
                    )
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        return items, total

    async def get_model(self, session: AsyncSession, model_id: str) -> ModelsRegistry:
        """Retrieve a model by public model_id."""
        model = await session.scalar(
            select(ModelsRegistry).where(ModelsRegistry.model_id == model_id)
        )
        if model is None:
            raise ModelNotFoundError(f"Model '{model_id}' not found.")
        return model

    async def update_model(
        self,
        session: AsyncSession,
        model_id: str,
        payload: ModelUpdateRequest,
    ) -> ModelsRegistry:
        """Update model tier, status, pricing, context window, or latency class."""
        model = await self.get_model(session, model_id)
        prev = self._snapshot(model)

        if payload.tier is not None:
            model.tier = payload.tier.value
        if payload.status is not None:
            model.status = payload.status.value
        if payload.context_window is not None:
            model.context_window = payload.context_window
        if payload.cost_per_million_tokens is not None:
            model.cost_per_million_tokens = payload.cost_per_million_tokens
        if payload.latency_class is not None:
            model.latency_class = payload.latency_class.value
        if payload.estimated_latency_ms is not None:
            model.estimated_latency_ms = payload.estimated_latency_ms
        if payload.description is not None:
            model.description = payload.description

        change_type = (
            f"status_{model.status}"
            if payload.status is not None and prev["status"] != model.status
            else "updated"
        )
        await self._audit.record_change(
            session,
            entity="model_registry",
            entity_id=model.model_id,
            change_type=change_type,
            actor=payload.actor,
            previous_value=prev,
            new_value=self._snapshot(model),
            commit=False,
        )
        await session.commit()
        await session.refresh(model)
        return model

    async def set_status(
        self,
        session: AsyncSession,
        model_id: str,
        *,
        status: ModelStatus,
        actor: str = "admin",
    ) -> ModelsRegistry:
        """Enable or disable a registered model."""
        return await self.update_model(
            session,
            model_id,
            ModelUpdateRequest(status=status, actor=actor),
        )

    @staticmethod
    def _snapshot(model: ModelsRegistry) -> dict:
        return {
            "model_name": model.model_name,
            "provider": model.provider,
            "tier": model.tier,
            "status": model.status,
            "context_window": model.context_window,
            "cost_per_million_tokens": model.cost_per_million_tokens,
            "latency_class": model.latency_class,
            "estimated_latency_ms": model.estimated_latency_ms,
        }
