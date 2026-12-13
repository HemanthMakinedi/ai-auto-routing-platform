"""API v1 router registry."""

from fastapi import APIRouter

from app.api.v1.analytics import router as analytics_router
from app.api.v1.classification import router as classification_router
from app.api.v1.datasets import router as datasets_router
from app.api.v1.evaluations import router as evaluations_router
from app.api.v1.experiments import router as experiments_router
from app.api.v1.fallbacks import router as fallbacks_router
from app.api.v1.models import router as models_router
from app.api.v1.routing import router as routing_router
from app.api.v1.shadow import router as shadow_router
from app.api.v1.simulations import router as simulations_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(models_router)
api_router.include_router(routing_router)
api_router.include_router(classification_router)
api_router.include_router(evaluations_router)
api_router.include_router(analytics_router)
api_router.include_router(shadow_router)
api_router.include_router(fallbacks_router)
api_router.include_router(simulations_router)
api_router.include_router(datasets_router)
api_router.include_router(experiments_router)
