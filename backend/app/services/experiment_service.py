"""Routing Experiment Framework comparing Strategy A vs B vs C with A/B delta calculations."""

import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.classification.classifier import ComplexityClassifier
from app.engines.evaluation_engine import RoutingEvaluationEngine
from app.models.benchmark import RoutingBenchmarkDataset
from app.models.enums import ModelStatus, ModelTier, RoutingEvaluationResult
from app.models.experiment import ExperimentResult, RoutingExperiment
from app.models.model_registry import ModelsRegistry
from app.models.routing_config import RoutingConfig
from app.routing.base import CandidateModelSpec, NoEligibleModelError, RoutingContext
from app.routing.registry import RouterRegistry
from app.schemas.phase6 import (
    ExperimentComparisonResponse,
    ExperimentCreateRequest,
    ExperimentResponse,
)
from app.services.audit_service import AuditService


class ExperimentNotFoundError(Exception):
    """Raised when an experiment cannot be located."""


class ExperimentConflictError(Exception):
    """Raised when (experiment_name, version) already exists."""


class ExperimentService:
    """Runs versioned strategy experiments and computes multi-dimensional A/B deltas."""

    def __init__(
        self,
        *,
        classifier: Optional[ComplexityClassifier] = None,
        router_registry: Optional[RouterRegistry] = None,
        eval_engine: Optional[RoutingEvaluationEngine] = None,
        audit_service: Optional[AuditService] = None,
    ) -> None:
        self._classifier = classifier or ComplexityClassifier()
        self._routers = router_registry or RouterRegistry()
        self._eval = eval_engine or RoutingEvaluationEngine()
        self._audit = audit_service or AuditService()

    async def run_experiment(
        self,
        session: AsyncSession,
        payload: ExperimentCreateRequest,
    ) -> RoutingExperiment:
        """Create a versioned RoutingExperiment and evaluate it across benchmark dataset items."""
        dup = await session.scalar(
            select(RoutingExperiment).where(
                RoutingExperiment.experiment_name == payload.experiment_name,
                RoutingExperiment.version == payload.version,
            )
        )
        if dup is not None:
            raise ExperimentConflictError(
                f"Experiment '{payload.experiment_name}' version '{payload.version}' already exists."
            )

        ds: Optional[RoutingBenchmarkDataset] = None
        if payload.dataset_id:
            ds = await session.scalar(
                select(RoutingBenchmarkDataset)
                .options(selectinload(RoutingBenchmarkDataset.items))
                .where(RoutingBenchmarkDataset.dataset_id == payload.dataset_id)
            )
        else:
            ds = await session.scalar(
                select(RoutingBenchmarkDataset)
                .options(selectinload(RoutingBenchmarkDataset.items))
                .order_by(RoutingBenchmarkDataset.created_at.asc())
            )
        if ds is None or not ds.items:
            raise ExperimentNotFoundError("No non-empty benchmark dataset found for experiment.")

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
            raise NoEligibleModelError("No enabled models available in registry.")

        cfg = await session.scalar(
            select(RoutingConfig).where(RoutingConfig.is_active.is_(True))
        )
        cost_w = payload.cost_weight if payload.cost_weight is not None else (cfg.cost_weight if cfg else 0.35)
        lat_w = payload.latency_weight if payload.latency_weight is not None else (cfg.latency_weight if cfg else 0.25)
        qual_w = payload.quality_weight if payload.quality_weight is not None else (cfg.quality_weight if cfg else 0.40)
        conf_t = cfg.confidence_threshold if cfg else 0.65

        large_models = [s for s in specs if s.tier == ModelTier.LARGE.value]
        baseline_spec = (
            min(large_models, key=lambda s: s.cost_per_million_tokens)
            if large_models
            else max(specs, key=lambda s: s.cost_per_million_tokens)
        )
        router = self._routers.get(payload.strategy.value)

        exp = RoutingExperiment(
            experiment_id=str(uuid.uuid4()),
            experiment_name=payload.experiment_name,
            strategy=payload.strategy.value,
            version=payload.version,
            description=payload.description,
            config_payload={
                "dataset_id": ds.dataset_id,
                "dataset_name": ds.dataset_name,
                "cost_weight": cost_w,
                "latency_weight": lat_w,
                "quality_weight": qual_w,
            },
        )
        session.add(exp)
        await session.flush()

        correct = acceptable = over = under = fallbacks = 0
        q_scores: list[float] = []
        tot_cost = base_cost = tot_lat = base_lat = 0.0
        fault_interval = (
            max(1, round(1.0 / payload.simulated_fault_rate))
            if payload.simulated_fault_rate > 0
            else None
        )

        for idx, item in enumerate(ds.items):
            cls_res = self._classifier.classify(item.query)
            est_toks = cls_res.features.estimated_tokens
            ctx = RoutingContext(
                request_id=f"exp-{exp.experiment_id}-{idx}",
                query=item.query,
                estimated_tokens=est_toks,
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
            chosen = next(s for s in specs if s.model_id == decision.selected_model_id)
            ev = self._eval.evaluate(
                expected_tier=item.expected_tier,
                selected_tier=decision.selected_tier.value,
                confidence_score=decision.confidence_score,
            )
            if ev.result == RoutingEvaluationResult.CORRECT:
                correct += 1
            elif ev.result == RoutingEvaluationResult.ACCEPTABLE:
                acceptable += 1
            if ev.is_overrouting:
                over += 1
            if ev.is_underrouting:
                under += 1
            q_scores.append(ev.quality_score)

            out_t = 24 if chosen.tier == "small" else (64 if chosen.tier == "medium" else 140)
            tot_cost += ((est_toks + out_t) / 1_000_000.0) * chosen.cost_per_million_tokens
            base_cost += ((est_toks + 140) / 1_000_000.0) * baseline_spec.cost_per_million_tokens

            is_fb = fault_interval is not None and ((idx + 1) % fault_interval == 0)
            if is_fb:
                fallbacks += 1
            tot_lat += chosen.estimated_latency_ms + (40.0 if is_fb else 0.0)
            base_lat += baseline_spec.estimated_latency_ms

        n = len(ds.items)
        avg_lat = round(tot_lat / n, 2)
        base_avg_lat = round(base_lat / n, 2)

        session.add(
            ExperimentResult(
                result_id=str(uuid.uuid4()),
                experiment_id=exp.id,
                dataset_id=ds.id,
                total_items=n,
                accuracy=round((correct / n) * 100.0, 2),
                acceptable_rate=round((acceptable / n) * 100.0, 2),
                overrouting_rate=round((over / n) * 100.0, 2),
                underrouting_rate=round((under / n) * 100.0, 2),
                avg_quality_score=round(sum(q_scores) / n, 4),
                total_cost=round(tot_cost, 6),
                cost_savings=round(max(0.0, base_cost - tot_cost), 6),
                avg_latency_ms=avg_lat,
                latency_savings=round(max(0.0, base_avg_lat - avg_lat), 2),
                fallback_rate=round((fallbacks / n) * 100.0, 2),
            )
        )
        await self._audit.record_change(
            session,
            entity="experiment",
            entity_id=exp.experiment_id,
            change_type="created",
            actor=payload.actor,
            new_value={
                "experiment_name": exp.experiment_name,
                "strategy": exp.strategy,
                "version": exp.version,
            },
            commit=False,
        )
        await session.commit()
        return await self.get_experiment(session, exp.experiment_id)

    async def list_experiments(self, session: AsyncSession) -> list[RoutingExperiment]:
        """List routing experiments with results newest-first."""
        return list(
            (
                await session.scalars(
                    select(RoutingExperiment)
                    .options(selectinload(RoutingExperiment.results))
                    .order_by(
                        RoutingExperiment.created_at.desc(), RoutingExperiment.id.desc()
                    )
                    .execution_options(populate_existing=True)
                )
            ).all()
        )

    async def get_experiment(
        self, session: AsyncSession, experiment_id: str
    ) -> RoutingExperiment:
        """Fetch experiment details + results."""
        row = await session.scalar(
            select(RoutingExperiment)
            .options(selectinload(RoutingExperiment.results))
            .where(RoutingExperiment.experiment_id == experiment_id)
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise ExperimentNotFoundError(f"Experiment '{experiment_id}' not found.")
        return row

    async def compare_experiments(
        self,
        session: AsyncSession,
        *,
        experiment_a_id: str,
        experiment_b_id: str,
    ) -> ExperimentComparisonResponse:
        """Compute accuracy_delta, cost_delta, latency_delta, quality_delta, fallback_delta (B vs A)."""
        exp_a = await self.get_experiment(session, experiment_a_id)
        exp_b = await self.get_experiment(session, experiment_b_id)
        if not exp_a.results or not exp_b.results:
            raise ExperimentNotFoundError("Both experiments must have computed results to compare.")

        res_a = exp_a.results[0]
        res_b = exp_b.results[0]

        acc_delta = round(res_b.accuracy - res_a.accuracy, 2)
        cost_delta = round(res_b.total_cost - res_a.total_cost, 6)
        savings_delta = round(res_b.cost_savings - res_a.cost_savings, 6)
        lat_delta = round(res_b.avg_latency_ms - res_a.avg_latency_ms, 2)
        lat_sav_delta = round(res_b.latency_savings - res_a.latency_savings, 2)
        qual_delta = round(res_b.avg_quality_score - res_a.avg_quality_score, 4)
        fb_delta = round(res_b.fallback_rate - res_a.fallback_rate, 2)

        score_b = (qual_delta * 100.0) + (acc_delta * 0.5) - (cost_delta * 1000.0)
        winner = (
            exp_b.experiment_name
            if score_b > 0.01
            else (exp_a.experiment_name if score_b < -0.01 else "tie")
        )

        return ExperimentComparisonResponse(
            experiment_a=ExperimentResponse.model_validate(exp_a),
            experiment_b=ExperimentResponse.model_validate(exp_b),
            accuracy_delta=acc_delta,
            cost_delta=cost_delta,
            cost_savings_delta=savings_delta,
            latency_delta=lat_delta,
            latency_savings_delta=lat_sav_delta,
            quality_delta=qual_delta,
            fallback_delta=fb_delta,
            winner=winner,
        )
