"""Health and readiness endpoints (`GET /health` and `GET /ready`)."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Settings, get_db, get_settings
from app.models.enums import ModelStatus
from app.models.model_registry import ModelsRegistry
from app.models.routing_config import RoutingConfig
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Liveness check confirming API process is running."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> ReadinessResponse:
    """Readiness check verifying DB connectivity, active RoutingConfig, and enabled models."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            database="disconnected",
            routing_config_active=False,
            enabled_models_count=0,
            tiers_available=[],
            tier_counts={},
            reason=f"Database error: {type(exc).__name__}",
        )

    active_cfg = await db.scalar(
        select(RoutingConfig).where(RoutingConfig.is_active.is_(True))
    )
    enabled_models = list(
        (
            await db.scalars(
                select(ModelsRegistry).where(
                    ModelsRegistry.status == ModelStatus.ENABLED.value
                )
            )
        ).all()
    )
    tier_counts: dict[str, int] = {}
    for m in enabled_models:
        tier_counts[m.tier] = tier_counts.get(m.tier, 0) + 1

    if active_cfg is None or len(enabled_models) == 0:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            database="connected",
            routing_config_active=active_cfg is not None,
            enabled_models_count=len(enabled_models),
            tiers_available=sorted(tier_counts.keys()),
            tier_counts=tier_counts,
            reason="Missing active routing_configs or enabled models in registry.",
        )

    return ReadinessResponse(
        status="ready",
        database="connected",
        routing_config_active=True,
        enabled_models_count=len(enabled_models),
        tiers_available=sorted(tier_counts.keys()),
        tier_counts=tier_counts,
        reason=None,
    )
