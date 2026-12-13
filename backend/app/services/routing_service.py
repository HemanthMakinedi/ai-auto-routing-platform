"""Routing orchestration service connecting classification, routers, providers, cost baseline, and persistence."""

import uuid
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.classification.classifier import ComplexityClassifier
from app.core.config import Settings, get_settings
from app.core.security import sanitize_mapping, scrub_secrets
from app.engines.evaluation_engine import RoutingEvaluationEngine
from app.engines.fallback_engine import FallbackEngine
from app.engines.shadow_engine import ShadowRoutingEngine
from app.models.enums import ComplexityTier, ModelStatus, ModelTier, RoutingStatus
from app.models.model_registry import ModelsRegistry
from app.models.routing import (
    FallbackEvent,
    RoutingArtifact,
    RoutingDecisionRecord,
    RoutingEvaluation,
    RoutingRequest,
    ShadowDecision,
)
from app.models.routing_config import RoutingConfig
from app.routing.base import (
    CandidateModelSpec,
    NoEligibleModelError,
    RoutingContext,
)
from app.routing.provider import (
    BaseExecutionProvider,
    MockExecutionProvider,
    OpenAICompatibleProvider,
    ProviderError,
)
from app.routing.registry import RouterRegistry
from app.schemas.routing import RouteQueryRequest


class RoutingNotFoundError(Exception):
    """Raised when a RoutingRequest cannot be located."""


def _compute_tier_costs(
    models: list[CandidateModelSpec],
    total_tokens: int,
    actual_cost_per_million: float,
    expected_tier: str,
) -> dict[str, float]:
    """Calculate actual cost, per-tier counterfactual costs, savings, and lost savings."""
    def _min_tier_price(tier_name: str, fallback: float) -> float:
        prices = [m.cost_per_million_tokens for m in models if m.tier == tier_name]
        return min(prices) if prices else fallback

    small_price = _min_tier_price(ModelTier.SMALL.value, actual_cost_per_million)
    medium_price = _min_tier_price(ModelTier.MEDIUM.value, actual_cost_per_million)
    large_price = _min_tier_price(ModelTier.LARGE.value, actual_cost_per_million)

    factor = total_tokens / 1_000_000.0
    actual_cost = round(factor * actual_cost_per_million, 8)
    cost_if_small = round(factor * small_price, 8)
    cost_if_medium = round(factor * medium_price, 8)
    cost_if_large = round(factor * large_price, 8)

    cost_savings = round(max(0.0, cost_if_large - actual_cost), 8)
    optimal_map = {
        ModelTier.SMALL.value: cost_if_small,
        ModelTier.MEDIUM.value: cost_if_medium,
        ModelTier.LARGE.value: cost_if_large,
    }
    optimal_cost = optimal_map.get(expected_tier, cost_if_medium)
    cost_lost = round(max(0.0, actual_cost - optimal_cost), 8)
    cost_efficiency = (
        round(cost_savings / cost_if_large, 4) if cost_if_large > 0 else 0.0
    )
    return {
        "cost": actual_cost,
        "cost_if_small": cost_if_small,
        "cost_if_medium": cost_if_medium,
        "cost_if_large": cost_if_large,
        "cost_savings": cost_savings,
        "cost_lost": cost_lost,
        "cost_efficiency": cost_efficiency,
    }


class RoutingOrchestratorService:
    """Coordinates classification, routing decision, execution, cost calculation, and persistence."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        router_registry: Optional[RouterRegistry] = None,
        provider: Optional[BaseExecutionProvider] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._routers = router_registry or RouterRegistry()
        if provider is not None:
            self._provider = provider
        elif self._settings.provider_mode == "live":
            self._provider = OpenAICompatibleProvider(self._settings)
        else:
            self._provider = MockExecutionProvider()

    async def route_query(
        self,
        session: AsyncSession,
        payload: RouteQueryRequest,
    ) -> RoutingRequest:
        """Analyze query, route to optimal model, execute, and persist decision + artifacts."""
        config = await session.scalar(
            select(RoutingConfig).where(RoutingConfig.is_active.is_(True))
        )
        strategy_name = (
            payload.router_strategy.value
            if payload.router_strategy
            else (config.default_router if config else self._settings.default_router)
        )
        cost_w = (
            payload.cost_weight
            if payload.cost_weight is not None
            else (config.cost_weight if config else self._settings.cost_weight)
        )
        lat_w = (
            payload.latency_weight
            if payload.latency_weight is not None
            else (config.latency_weight if config else self._settings.latency_weight)
        )
        qual_w = (
            payload.quality_weight
            if payload.quality_weight is not None
            else (config.quality_weight if config else self._settings.quality_weight)
        )
        conf_thresh = (
            payload.confidence_threshold
            if payload.confidence_threshold is not None
            else (
                config.confidence_threshold
                if config
                else self._settings.confidence_threshold
            )
        )

        db_models = list((await session.scalars(select(ModelsRegistry))).all())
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
            for m in db_models
        ]

        request_id = str(uuid.uuid4())
        safe_query = scrub_secrets(payload.query)
        cls_res = ComplexityClassifier().classify(safe_query)
        cls_out = cls_res.to_artifact_dict()

        trace_steps: list[dict[str, Any]] = [
            {"step": "received", "status": RoutingStatus.CREATED.value},
            {
                "step": "classified",
                "status": RoutingStatus.CLASSIFIED.value,
                "classification": cls_res.tier.value,
                "complexity_score": cls_res.complexity_score,
                "confidence": cls_res.confidence_score,
                "features": cls_out["features"],
                "feature_contributions": cls_out["feature_contributions"],
                "explanation": cls_res.explanation,
            },
        ]

        context = RoutingContext(
            request_id=request_id,
            query=safe_query,
            estimated_tokens=cls_out["features"]["estimated_tokens"],
            complexity_score=cls_res.complexity_score,
            classification=cls_res.tier.value,
            confidence_score=cls_res.confidence_score,
            classification_reason=cls_res.explanation,
            cost_weight=cost_w,
            latency_weight=lat_w,
            quality_weight=qual_w,
            confidence_threshold=conf_thresh,
        )

        router = self._routers.get(strategy_name)
        decision = router.route(context, specs)

        trace_steps.append(
            {
                "step": "routed",
                "status": RoutingStatus.ROUTED.value,
                "router": decision.router_name,
                "selected_tier": decision.selected_tier.value,
                "selected_model": decision.selected_model,
                "reason": decision.reason,
            }
        )

        chosen_spec = next(
            s for s in specs if s.model_id == decision.selected_model_id
        )

        # Persist initial pre-terminal RoutingRequest so state transitions are explicit
        req_row = RoutingRequest(
            request_id=request_id,
            query=safe_query,
            feature_values={
                "features": cls_out["features"],
                "contributions": cls_out["feature_contributions"],
            },
            complexity_score=cls_res.complexity_score,
            classification=cls_res.tier.value,
            confidence=cls_res.confidence_score,
            classification_reason=cls_res.explanation,
            router_strategy=strategy_name,
            selected_tier=decision.selected_tier.value,
            selected_model_id=decision.selected_model_db_id,
            selected_model=decision.selected_model,
            status=RoutingStatus.ROUTED.value,
            trace_steps=trace_steps,
        )
        session.add(req_row)
        await session.flush()

        session.add(
            RoutingDecisionRecord(
                decision_id=str(uuid.uuid4()),
                request_id=req_row.id,
                router_name=decision.router_name,
                selected_tier=decision.selected_tier.value,
                selected_model=decision.selected_model,
                decision_reason=decision.reason,
                confidence=decision.confidence_score,
            )
        )

        expected_tier_map = {
            ComplexityTier.SIMPLE.value: ModelTier.SMALL.value,
            ComplexityTier.MEDIUM.value: ModelTier.MEDIUM.value,
            ComplexityTier.COMPLEX.value: ModelTier.LARGE.value,
        }
        expected_tier = (
            payload.expected_tier.value
            if payload.expected_tier is not None
            else expected_tier_map[cls_res.tier.value]
        )
        eval_outcome = RoutingEvaluationEngine().evaluate(
            expected_tier=expected_tier,
            selected_tier=decision.selected_tier.value,
            confidence_score=decision.confidence_score,
        )
        session.add(
            RoutingEvaluation(
                evaluation_id=str(uuid.uuid4()),
                request_id=req_row.id,
                expected_tier=eval_outcome.expected_tier,
                selected_tier=eval_outcome.selected_tier,
                result=eval_outcome.result.value,
                quality_score=eval_outcome.quality_score,
                is_overrouting=eval_outcome.is_overrouting,
                is_underrouting=eval_outcome.is_underrouting,
                confidence_score=eval_outcome.confidence_score,
                explanation=eval_outcome.explanation,
            )
        )

        debug_data: dict[str, Any] = {
            "provider_mode": self._settings.provider_mode,
            "simulate_fault": payload.simulate_fault,
        }

        try:
            exec_res = await self._provider.execute(
                query=safe_query,
                model=chosen_spec,
                timeout_seconds=self._settings.routing_timeout_seconds,
                simulate_fault=payload.simulate_fault,
            )
            req_row.status = RoutingStatus.EXECUTED.value
            total_tokens = exec_res.input_tokens + exec_res.output_tokens
            enabled_specs = [s for s in specs if s.status == ModelStatus.ENABLED.value]
            costs = _compute_tier_costs(
                enabled_specs,
                total_tokens,
                chosen_spec.cost_per_million_tokens,
                expected_tier,
            )
            req_row.input_tokens = exec_res.input_tokens
            req_row.output_tokens = exec_res.output_tokens
            req_row.latency = exec_res.latency_ms
            req_row.cost = costs["cost"]
            req_row.cost_if_small = costs["cost_if_small"]
            req_row.cost_if_medium = costs["cost_if_medium"]
            req_row.cost_if_large = costs["cost_if_large"]
            req_row.cost_savings = costs["cost_savings"]
            req_row.cost_lost = costs["cost_lost"]
            req_row.cost_efficiency = costs["cost_efficiency"]
            req_row.response_text = scrub_secrets(exec_res.response_text)
            trace_steps.append(
                {
                    "step": "executed",
                    "status": RoutingStatus.EXECUTED.value,
                    "latency_ms": exec_res.latency_ms,
                    "tokens": total_tokens,
                    "cost": costs["cost"],
                }
            )
            trace_steps.append(
                {
                    "step": "completed",
                    "status": RoutingStatus.COMPLETED.value,
                }
            )
            req_row.trace_steps = trace_steps
            req_row.status = RoutingStatus.COMPLETED.value
        except ProviderError as exc:
            debug_data["error"] = scrub_secrets(str(exc))
            debug_data["trigger_type"] = exc.trigger_type

            if payload.enable_fallback:
                req_row.status = RoutingStatus.FALLBACK_TRIGGERED.value
                req_row.fallback_used = True
                fb_res = await FallbackEngine().recover(
                    query=safe_query,
                    trigger_type=exc.trigger_type,
                    failed_model=chosen_spec,
                    candidates=specs,
                    provider=self._provider,
                    timeout_seconds=self._settings.routing_timeout_seconds,
                    simulate_fallback_fault=payload.simulate_fallback_fault,
                )
                session.add(
                    FallbackEvent(
                        event_id=str(uuid.uuid4()),
                        request_id=req_row.id,
                        trigger_type=fb_res.trigger_type,
                        action_taken=fb_res.action_taken.value,
                        outcome=fb_res.outcome.value,
                        reason=fb_res.reason,
                        original_model=fb_res.original_model,
                        fallback_model=fb_res.fallback_model,
                        recovery_success=fb_res.recovery_success,
                        recovery_latency=fb_res.recovery_latency_ms,
                    )
                )
                trace_steps.append(
                    {
                        "step": "fallback_triggered",
                        "status": RoutingStatus.FALLBACK_TRIGGERED.value,
                        "trigger_type": fb_res.trigger_type,
                        "action_taken": fb_res.action_taken.value,
                        "outcome": fb_res.outcome.value,
                        "fallback_model": fb_res.fallback_model,
                        "recovery_latency_ms": fb_res.recovery_latency_ms,
                        "reason": fb_res.reason,
                    }
                )
                if fb_res.recovery_success and fb_res.execution_result is not None:
                    exec_res = fb_res.execution_result
                    total_tokens = exec_res.input_tokens + exec_res.output_tokens
                    enabled_specs = [s for s in specs if s.status == ModelStatus.ENABLED.value]
                    costs = _compute_tier_costs(
                        enabled_specs,
                        total_tokens,
                        fb_res.fallback_spec.cost_per_million_tokens,
                        expected_tier,
                    )
                    req_row.input_tokens = exec_res.input_tokens
                    req_row.output_tokens = exec_res.output_tokens
                    req_row.latency = round(exec_res.latency_ms + fb_res.recovery_latency_ms, 2)
                    req_row.cost = costs["cost"]
                    req_row.cost_if_small = costs["cost_if_small"]
                    req_row.cost_if_medium = costs["cost_if_medium"]
                    req_row.cost_if_large = costs["cost_if_large"]
                    req_row.cost_savings = costs["cost_savings"]
                    req_row.cost_lost = costs["cost_lost"]
                    req_row.cost_efficiency = costs["cost_efficiency"]
                    req_row.response_text = scrub_secrets(exec_res.response_text)
                    trace_steps.append(
                        {
                            "step": "completed",
                            "status": RoutingStatus.COMPLETED.value,
                        }
                    )
                    req_row.trace_steps = trace_steps
                    req_row.status = RoutingStatus.COMPLETED.value
                else:
                    debug_data["fallback_error"] = scrub_secrets(fb_res.error_message or "")
                    trace_steps.append(
                        {
                            "step": "failed",
                            "status": RoutingStatus.FAILED.value,
                            "error": fb_res.reason,
                        }
                    )
                    req_row.trace_steps = trace_steps
                    req_row.status = RoutingStatus.FAILED.value
                    req_row.response_text = f"Execution & fallback failed: {debug_data['error']}"
            else:
                trace_steps.append(
                    {
                        "step": "failed",
                        "status": RoutingStatus.FAILED.value,
                        "error": debug_data["error"],
                        "trigger_type": exc.trigger_type,
                    }
                )
                req_row.trace_steps = trace_steps
                req_row.status = RoutingStatus.FAILED.value
                req_row.response_text = f"Execution failed: {debug_data['error']}"

        # Shadow Routing comparison (non-blocking conceptual diff; never alters user response)
        shadow_strategy = (
            payload.shadow_router.value
            if payload.shadow_router is not None
            else (config.shadow_router if config else self._settings.shadow_router)
        )
        if (
            payload.enable_shadow
            and shadow_strategy
            and (payload.shadow_router is not None or shadow_strategy != strategy_name)
        ):
            try:
                shadow_tokens = max(
                    16,
                    req_row.input_tokens + req_row.output_tokens
                    or (cls_out["features"]["estimated_tokens"] + 32),
                )
                shadow_out = ShadowRoutingEngine(self._routers).evaluate_shadow(
                    primary_decision=decision,
                    shadow_strategy=shadow_strategy,
                    context=context,
                    models=specs,
                    actual_total_tokens=shadow_tokens,
                    actual_cost=req_row.cost,
                    actual_latency_ms=req_row.latency or chosen_spec.estimated_latency_ms,
                )
                session.add(
                    ShadowDecision(
                        shadow_id=str(uuid.uuid4()),
                        request_id=req_row.id,
                        actual_router=shadow_out.actual_router,
                        shadow_router=shadow_out.shadow_router,
                        actual_decision=shadow_out.actual_decision,
                        shadow_decision=shadow_out.shadow_decision,
                        agreement=shadow_out.agreement,
                        tier_difference=shadow_out.tier_difference,
                        model_difference=shadow_out.model_difference,
                        cost_delta=shadow_out.cost_delta,
                        latency_delta=shadow_out.latency_delta,
                    )
                )
            except KeyError as exc:
                debug_data["shadow_error"] = scrub_secrets(str(exc))

        session.add(
            RoutingArtifact(
                artifact_id=str(uuid.uuid4()),
                request_id=req_row.id,
                classifier_output=sanitize_mapping(cls_out),
                router_scores=sanitize_mapping(decision.router_scores),
                candidate_models=decision.candidate_models,
                candidate_scores=(
                    sanitize_mapping(decision.candidate_scores)
                    if decision.candidate_scores is not None
                    else None
                ),
                rejection_reasons=(
                    sanitize_mapping(decision.rejection_reasons)
                    if decision.rejection_reasons is not None
                    else None
                ),
                debug_data=sanitize_mapping(debug_data),
            )
        )

        await session.commit()
        return await self.get_route_detail(session, request_id)

    async def list_routes(
        self,
        session: AsyncSession,
        *,
        router_strategy: Optional[str] = None,
        selected_tier: Optional[str] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[RoutingRequest], int]:
        """List and paginate persisted routing requests."""
        conditions = []
        if router_strategy:
            conditions.append(RoutingRequest.router_strategy == router_strategy)
        if selected_tier:
            conditions.append(RoutingRequest.selected_tier == selected_tier)
        if status:
            conditions.append(RoutingRequest.status == status)

        count_stmt = select(func.count(RoutingRequest.id))
        query_stmt = select(RoutingRequest)
        if conditions:
            count_stmt = count_stmt.where(*conditions)
            query_stmt = query_stmt.where(*conditions)

        total = int((await session.scalar(count_stmt)) or 0)
        items = list(
            (
                await session.scalars(
                    query_stmt.order_by(RoutingRequest.created_at.desc(), RoutingRequest.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        return items, total

    async def get_route_detail(
        self,
        session: AsyncSession,
        request_id: str,
    ) -> RoutingRequest:
        """Retrieve a single routed request along with its decisions and artifacts."""
        stmt = (
            select(RoutingRequest)
            .options(
                selectinload(RoutingRequest.decisions),
                selectinload(RoutingRequest.evaluations),
                selectinload(RoutingRequest.shadow_decisions),
                selectinload(RoutingRequest.fallback_events),
                selectinload(RoutingRequest.artifacts),
            )
            .where(RoutingRequest.request_id == request_id)
            .execution_options(populate_existing=True)
        )
        row = await session.scalar(stmt)
        if row is None:
            raise RoutingNotFoundError(f"Routing request '{request_id}' not found.")
        return row
