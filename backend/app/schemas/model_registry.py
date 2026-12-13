"""Pydantic schemas for Model Registry CRUD and status management."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import LatencyClass, ModelStatus, ModelTier


class ModelCreateRequest(BaseModel):
    """Payload to register a new LLM model in the dynamic registry."""

    model_name: str = Field(..., min_length=1, max_length=128)
    provider: str = Field(..., min_length=1, max_length=64)
    tier: ModelTier
    status: ModelStatus = ModelStatus.ENABLED
    context_window: int = Field(..., ge=512, le=10_000_000)
    cost_per_million_tokens: float = Field(..., ge=0.0)
    latency_class: LatencyClass = LatencyClass.MEDIUM
    estimated_latency_ms: float = Field(default=250.0, gt=0.0)
    description: Optional[str] = Field(default=None, max_length=2000)
    actor: str = Field(default="admin", min_length=1, max_length=128)


class ModelUpdateRequest(BaseModel):
    """Payload to update model metadata, pricing, latency class, or enable/disable status."""

    tier: Optional[ModelTier] = None
    status: Optional[ModelStatus] = None
    context_window: Optional[int] = Field(default=None, ge=512, le=10_000_000)
    cost_per_million_tokens: Optional[float] = Field(default=None, ge=0.0)
    latency_class: Optional[LatencyClass] = None
    estimated_latency_ms: Optional[float] = Field(default=None, gt=0.0)
    description: Optional[str] = Field(default=None, max_length=2000)
    actor: str = Field(default="admin", min_length=1, max_length=128)


class ModelResponse(BaseModel):
    """Serialized Model Registry record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    model_id: str
    model_name: str
    provider: str
    tier: ModelTier
    status: ModelStatus
    context_window: int
    cost_per_million_tokens: float
    latency_class: LatencyClass
    estimated_latency_ms: float
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class PaginatedModelsResponse(BaseModel):
    """Paginated list of registered models."""

    items: List[ModelResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
