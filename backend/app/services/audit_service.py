"""Immutable administrative audit log service."""

import logging
import uuid
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import sanitize_mapping
from app.models.audit_log import AuditLog

logger = logging.getLogger("app.audit")


class AuditService:
    """Writes and queries append-only audit logs with secret scrubbing."""

    async def record_change(
        self,
        session: AsyncSession,
        *,
        entity: str,
        entity_id: str,
        change_type: str,
        actor: str = "system",
        previous_value: Optional[dict[str, Any]] = None,
        new_value: Optional[dict[str, Any]] = None,
        commit: bool = True,
    ) -> AuditLog:
        """Persist an immutable audit log entry."""
        entry = AuditLog(
            audit_id=str(uuid.uuid4()),
            entity=entity,
            entity_id=entity_id,
            change_type=change_type,
            actor=actor,
            previous_value=sanitize_mapping(previous_value) if previous_value is not None else None,
            new_value=sanitize_mapping(new_value) if new_value is not None else None,
        )
        session.add(entry)
        if commit:
            await session.commit()
            await session.refresh(entry)
        else:
            await session.flush()

        logger.info(
            "Audit event recorded",
            extra={"entity": entity, "entity_id": entity_id, "change_type": change_type},
        )
        return entry

    async def list_logs(
        self,
        session: AsyncSession,
        *,
        entity: Optional[str] = None,
        entity_id: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditLog], int]:
        """Filter and paginate immutable audit logs."""
        conditions = []
        if entity:
            conditions.append(AuditLog.entity == entity)
        if entity_id:
            conditions.append(AuditLog.entity_id == entity_id)

        count_stmt = select(func.count(AuditLog.id))
        query_stmt = select(AuditLog)
        if conditions:
            count_stmt = count_stmt.where(*conditions)
            query_stmt = query_stmt.where(*conditions)

        total = int((await session.scalar(count_stmt)) or 0)
        rows = list(
            (
                await session.scalars(
                    query_stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        return rows, total
