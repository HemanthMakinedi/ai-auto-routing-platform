"""Idempotent database seeding for baseline routing configs, models registry, and benchmark dataset."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.benchmark import RoutingBenchmarkDataset, RoutingBenchmarkItem
from app.models.enums import ComplexityTier, LatencyClass, ModelStatus, ModelTier
from app.models.model_registry import ModelsRegistry
from app.models.routing_config import RoutingConfig


async def seed_initial_data(session: AsyncSession, settings: Settings) -> None:
    """Seed baseline routing configuration, tiered models, and starter benchmark dataset."""
    existing_cfg = await session.scalar(
        select(RoutingConfig).where(RoutingConfig.config_key == "default")
    )
    if existing_cfg is None:
        session.add(
            RoutingConfig(
                config_id=str(uuid.uuid4()),
                config_key="default",
                default_router=settings.default_router,
                shadow_router=settings.shadow_router,
                cost_weight=settings.cost_weight,
                latency_weight=settings.latency_weight,
                quality_weight=settings.quality_weight,
                confidence_threshold=settings.confidence_threshold,
                is_active=True,
            )
        )

    starter_models = [
        {
            "model_name": "fast-mini-small",
            "provider": "mock-openai",
            "tier": ModelTier.SMALL.value,
            "status": ModelStatus.ENABLED.value,
            "context_window": 16384,
            "cost_per_million_tokens": 0.15,
            "latency_class": LatencyClass.LOW.value,
            "estimated_latency_ms": 95.0,
            "description": "Low-cost fast tier for classification, translation, and simple QA.",
        },
        {
            "model_name": "lite-flash-small",
            "provider": "mock-groq",
            "tier": ModelTier.SMALL.value,
            "status": ModelStatus.ENABLED.value,
            "context_window": 32768,
            "cost_per_million_tokens": 0.18,
            "latency_class": LatencyClass.LOW.value,
            "estimated_latency_ms": 110.0,
            "description": "Peer small-tier fallback model for high-throughput simple queries.",
        },
        {
            "model_name": "balanced-pro-medium",
            "provider": "mock-openai",
            "tier": ModelTier.MEDIUM.value,
            "status": ModelStatus.ENABLED.value,
            "context_window": 65536,
            "cost_per_million_tokens": 1.25,
            "latency_class": LatencyClass.MEDIUM.value,
            "estimated_latency_ms": 240.0,
            "description": "Balanced medium tier for structured extraction, summaries, and moderate reasoning.",
        },
        {
            "model_name": "balanced-sonnet-medium",
            "provider": "mock-anthropic",
            "tier": ModelTier.MEDIUM.value,
            "status": ModelStatus.ENABLED.value,
            "context_window": 100000,
            "cost_per_million_tokens": 1.50,
            "latency_class": LatencyClass.MEDIUM.value,
            "estimated_latency_ms": 270.0,
            "description": "Peer medium-tier fallback model for data extraction and JSON tasks.",
        },
        {
            "model_name": "frontier-reasoning-large",
            "provider": "mock-openai",
            "tier": ModelTier.LARGE.value,
            "status": ModelStatus.ENABLED.value,
            "context_window": 200000,
            "cost_per_million_tokens": 10.00,
            "latency_class": LatencyClass.HIGH.value,
            "estimated_latency_ms": 680.0,
            "description": "Frontier tier for architecture design, multi-step planning, and long-context research.",
        },
        {
            "model_name": "frontier-opus-large",
            "provider": "mock-anthropic",
            "tier": ModelTier.LARGE.value,
            "status": ModelStatus.ENABLED.value,
            "context_window": 200000,
            "cost_per_million_tokens": 12.00,
            "latency_class": LatencyClass.HIGH.value,
            "estimated_latency_ms": 740.0,
            "description": "Peer large-tier fallback model for mission-critical complex reasoning.",
        },
    ]

    for spec in starter_models:
        exists = await session.scalar(
            select(ModelsRegistry).where(
                ModelsRegistry.provider == spec["provider"],
                ModelsRegistry.model_name == spec["model_name"],
            )
        )
        if exists is None:
            session.add(ModelsRegistry(model_id=str(uuid.uuid4()), **spec))

    existing_ds = await session.scalar(
        select(RoutingBenchmarkDataset).where(
            RoutingBenchmarkDataset.dataset_name == "routing-core-suite",
            RoutingBenchmarkDataset.dataset_version == "1.0.0",
        )
    )
    if existing_ds is None:
        ds = RoutingBenchmarkDataset(
            dataset_id=str(uuid.uuid4()),
            dataset_name="routing-core-suite",
            dataset_version="1.0.0",
            description="Starter routing benchmark covering Simple, Medium, and Complex queries.",
        )
        session.add(ds)
        await session.flush()
        starter_cases = [
            (
                "Translate hello to Spanish",
                ModelTier.SMALL.value,
                ComplexityTier.SIMPLE.value,
                "Simple single-phrase translation task.",
            ),
            (
                "What is 2+2?",
                ModelTier.SMALL.value,
                ComplexityTier.SIMPLE.value,
                "Trivial arithmetic lookup.",
            ),
            (
                "Extract invoice_id, vendor, and total amount into strict JSON from this receipt.",
                ModelTier.MEDIUM.value,
                ComplexityTier.MEDIUM.value,
                "Structured JSON data extraction.",
            ),
            (
                "Summarize the quarterly revenue drivers and operational risks in 5 bullet points.",
                ModelTier.MEDIUM.value,
                ComplexityTier.MEDIUM.value,
                "Moderate analytical summarization.",
            ),
            (
                "Design a fault-tolerant multi-region banking architecture with active-active replication, idempotency guarantees, and regulatory audit trails.",
                ModelTier.LARGE.value,
                ComplexityTier.COMPLEX.value,
                "Multi-step distributed system architecture with multiple constraints.",
            ),
        ]
        for query, exp_tier, exp_comp, reason in starter_cases:
            session.add(
                RoutingBenchmarkItem(
                    item_id=str(uuid.uuid4()),
                    dataset_id=ds.id,
                    query=query,
                    expected_tier=exp_tier,
                    expected_complexity=exp_comp,
                    reason=reason,
                )
            )

    await session.commit()
