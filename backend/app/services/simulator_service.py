"""Offline Simulator Service evaluating N requests against `always_large_model` baseline and persisting traces."""

import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.classification.classifier import ComplexityClassifier
from app.engines.evaluation_engine import RoutingEvaluationEngine
from app.models.benchmark import RoutingBenchmarkDataset
from app.models.enums import ModelStatus, ModelTier
from app.models.model_registry import ModelsRegistry
from app.models.routing_config import RoutingConfig
from app.models.simulation import SimulationRun
from app.routing.base import CandidateModelSpec, NoEligibleModelError, RoutingContext
from app.routing.registry import RouterRegistry
from app.schemas.phase6 import SimulationRunRequest

_DEFAULT_WORKLOAD: list[tuple[str, str]] = [
    ("Translate hello to Spanish", ModelTier.SMALL.value),
    ("What is 2+2?", ModelTier.SMALL.value),
    ("Classify sentiment of: Great fast service!", ModelTier.SMALL.value),
    ("Define idempotency in one sentence.", ModelTier.SMALL.value),
    ("Extract invoice_id and total into strict JSON from this receipt.", ModelTier.MEDIUM.value),
    ("Summarize quarterly revenue risks in 5 bullet points.", ModelTier.MEDIUM.value),
    ("Compare SQL vs NoSQL tradeoffs for analytics workloads.", ModelTier.MEDIUM.value),
    (
        "Design a fault-tolerant distributed banking architecture with active replication and audit trails.",
        ModelTier.LARGE.value,
    ),
    (
        "Architect a multi-region microservice pipeline with distributed consensus and migration plan.",
        ModelTier.LARGE.value,
    ),
]


class SimulatorService:
    """Runs offline 100/500/1000-request simulations against live ModelRegistry pricing & latency."""

    def __init__(
        self,
        *,
        classifier: Optional[ComplexityClassifier] = None,
        router_registry: Optional[RouterRegistry] = None,
        eval_engine: Optional[RoutingEvaluationEngine] = None,
    ) -> None:
        self._classifier = classifier or ComplexityClassifier()
        self._routers = router_registry or RouterRegistry()
        self._eval = eval_engine or RoutingEvaluationEngine()

    async def run_simulation(
        self,
        session: AsyncSession,
        payload: SimulationRunRequest,
    ) -> SimulationRun:
        """Simulate `request_count` offline queries, compare vs `always_large_model`, and store trace_data."""
        config = await session.scalar(
            select(RoutingConfig).where(RoutingConfig.is_active.is_(True))
        )
        cost_w = payload.cost_weight if payload.cost_weight is not None else (config.cost_weight if config else 0.35)
        lat_w = payload.latency_weight if payload.latency_weight is not None else (config.latency_weight if config else 0.25)
        qual_w = payload.quality_weight if payload.quality_weight is not None else (config.quality_weight if config else 0.40)
        conf_t = config.confidence_threshold if config else 0.65

        models = list(
            (
                await session.scalars(
                    select(ModelsRegistry).where(
                        ModelsRegistry.status == ModelStatus.ENABLED.value
                    )
                )
            ).all()
        )
        specs = [
            CandidateModelSpec(
                db_id=m.id,
                model_id=m.model_id,
                model_name=m.model_name,
                provider=m.provider,
                tier=m.tier,
                status=m.status,
                context_window=m.context_window,
                cost_per_million_tokens=m.cost_per_million_tokens,
                latency_class=m.latency_class,
                estimated_latency_ms=m.estimated_latency_ms,
            )
            for m in models
        ]
        if not specs:
            raise NoEligibleModelError("No enabled models available in registry for simulation.")

        large_models = sorted(
            [s for s in specs if s.tier == ModelTier.LARGE.value],
            key=lambda s: s.cost_per_million_tokens,
        )
        baseline_spec = large_models[0] if large_models else max(specs, key=lambda s: s.cost_per_million_tokens)

        workload = list(_DEFAULT_WORKLOAD)
        if payload.dataset_id:
            ds = await session.scalar(
                select(RoutingBenchmarkDataset)
                .options(selectinload(RoutingBenchmarkDataset.items))
                .where(RoutingBenchmarkDataset.dataset_id == payload.dataset_id)
            )
            if ds and ds.items:
                workload = [(i.query, i.expected_tier) for i in ds.items]

        router = self._routers.get(payload.strategy.value)
        tier_dist: dict[str, int] = {t.value: 0 for t in ModelTier}
        total_cost = 0.0
        baseline_cost = 0.0
        total_lat = 0.0
        baseline_lat = 0.0
        quality_scores: list[float] = []
        fallback_triggers = 0
        traces: list[dict[str, Any]] = []

        fault_interval = (
            max(1, round(1.0 / payload.simulated_fault_rate))
            if payload.simulated_fault_rate > 0
            else None
        )

        for idx in range(payload.request_count):
            query, expected_tier = workload[idx % len(workload)]
            cls_res = self._classifier.classify(query)
            cls_dict = cls_res.to_artifact_dict()

            ctx = RoutingContext(
                request_id=f"sim-{idx}",
                query=query,
                estimated_tokens=cls_dict["features"]["estimated_tokens"],
                complexity_score=cls_res.complexity_score,
                classification=cls_res.tier.value,
                confidence_score=cls_res.confidence_score,
                classification_reason=cls_res.explanation,
                cost_weight=cost_w,
                latency_weight=lat_w,
                quality_weight=qual_w,
                confidence_threshold=conf_t,
            )
            decision = router.route(ctx, specs)
            chosen_spec = next(
                s for s in specs if s.model_id == decision.selected_model_id
            )

            out_tokens = 24 if chosen_spec.tier == "small" else (64 if chosen_spec.tier == "medium" else 140)
            req_tokens = cls_dict["features"]["estimated_tokens"] + out_tokens
            base_tokens = cls_dict["features"]["estimated_tokens"] + 140

            req_cost = (req_tokens / 1_000_000.0) * chosen_spec.cost_per_million_tokens
            base_cost = (base_tokens / 1_000_000.0) * baseline_spec.cost_per_million_tokens

            is_fb = fault_interval is not None and ((idx + 1) % fault_interval == 0)
            if is_fb:
                fallback_triggers += 1
            req_lat = chosen_spec.estimated_latency_ms + (45.0 if is_fb else 0.0)

            tier_dist[decision.selected_tier.value] = (
                tier_dist.get(decision.selected_tier.value, 0) + 1
            )
            total_cost += req_cost
            baseline_cost += base_cost
            total_lat += req_lat
            baseline_lat += baseline_spec.estimated_latency_ms

            eval_out = self._eval.evaluate(
                expected_tier=expected_tier,
                selected_tier=decision.selected_tier.value,
                confidence_score=decision.confidence_score,
            )
            quality_scores.append(eval_out.quality_score)

            # Persist trace data cleanly (store sample or all <= 200 items + full metadata for larger runs)
            if len(traces) < 100 or idx == payload.request_count - 1:
                traces.append(
                    {
                        "index": idx,
                        "query": query,
                        "classification_output": cls_dict,
                        "routing_decision": {
                            "selected_tier": decision.selected_tier.value,
                            "selected_model": decision.selected_model,
                            "reason": decision.reason,
                            "fallback_triggered": is_fb,
                        },
                        "candidate_scores": decision.candidate_scores,
                    }
                )

        est_cost = round(total_cost, 6)
        base_cost_r = round(baseline_cost, 6)
        est_savings = round(max(0.0, base_cost_r - est_cost), 6)
        avg_lat = round(total_lat / payload.request_count, 2)
        base_avg_lat = round(baseline_lat / payload.request_count, 2)
        lat_savings = round(max(0.0, base_avg_lat - avg_lat), 2)
        avg_quality = round(sum(quality_scores) / len(quality_scores), 4)
        fb_rate = round((fallback_triggers / payload.request_count) * 100.0, 2)

        sim = SimulationRun(
            simulation_id=str(uuid.uuid4()),
            strategy=payload.strategy.value,
            request_count=payload.request_count,
            tier_distribution=tier_dist,
            estimated_cost=est_cost,
            baseline_large_cost=base_cost_r,
            baseline_model_name=f"always_large_model ({baseline_spec.model_name})",
            estimated_savings=est_savings,
            estimated_latency_ms=avg_lat,
            baseline_large_latency_ms=base_avg_lat,
            estimated_latency_savings_ms=lat_savings,
            estimated_quality_impact=avg_quality,
            estimated_fallback_rate=fb_rate,
            summary_payload={
                "cost_savings_percent": round(
                    (est_savings / base_cost_r) * 100.0, 2
                )
                if base_cost_r > 0
                else 0.0,
                "latency_savings_percent": round(
                    (lat_savings / base_avg_lat) * 100.0, 2
                )
                if base_avg_lat > 0
                else 0.0,
                "fallback_events_simulated": fallback_triggers,
                "trace_samples_stored": len(traces),
            },
            trace_data={
                "classification_outputs": [t["classification_output"] for t in traces],
                "routing_decisions": [t["routing_decision"] for t in traces],
                "candidate_scores": [t["candidate_scores"] for t in traces],
                "traces": traces,
            },
        )
        session.add(sim)
        await session.commit()
        await session.refresh(sim)
        return sim

    async def list_simulations(self, session: AsyncSession) -> list[SimulationRun]:
        """List historical simulation runs newest-first."""
        return list(
            (
                await session.scalars(
                    select(SimulationRun).order_by(
                        SimulationRun.created_at.desc(), SimulationRun.id.desc()
                    )
                )
            ).all()
        )

    async def get_simulation(
        self, session: AsyncSession, simulation_id: str
    ) -> Optional[SimulationRun]:
        """Fetch single simulation run by simulation_id."""
        return await session.scalar(
            select(SimulationRun).where(SimulationRun.simulation_id == simulation_id)
        )
