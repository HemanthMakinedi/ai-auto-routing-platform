"""Analytics & Snapshot service computing routing, cost optimization, and latency metrics from DB records."""

import math
import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utc_now
from app.models.analytics_snapshot import AnalyticsSnapshot
from app.models.enums import ModelTier, RoutingEvaluationResult, RoutingStatus
from app.models.routing import (
    FallbackEvent,
    RoutingArtifact,
    RoutingEvaluation,
    RoutingRequest,
)


def compute_percentile(values: list[float], pct: float) -> float:
    """Linear-interpolation percentile calculation (`0 <= pct <= 100`)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    idx = (len(ordered) - 1) * (pct / 100.0)
    low = math.floor(idx)
    high = math.ceil(idx)
    if low == high:
        return round(ordered[int(idx)], 3)
    weight = idx - low
    return round(ordered[low] * (1.0 - weight) + ordered[high] * weight, 3)


class AnalyticsService:
    """Computes Routing, Cost Optimization, Performance metrics and persists snapshots."""

    async def _load_requests_and_evals(
        self,
        session: AsyncSession,
        *,
        router_strategy: Optional[str] = None,
    ) -> tuple[list[RoutingRequest], list[RoutingEvaluation], list[RoutingArtifact]]:
        req_stmt = select(RoutingRequest).order_by(RoutingRequest.created_at.asc())
        if router_strategy:
            req_stmt = req_stmt.where(RoutingRequest.router_strategy == router_strategy)
        requests = list((await session.scalars(req_stmt)).all())
        if not requests:
            return [], [], []

        req_ids = [r.id for r in requests]
        evals = list(
            (
                await session.scalars(
                    select(RoutingEvaluation).where(
                        RoutingEvaluation.request_id.in_(req_ids)
                    )
                )
            ).all()
        )
        artifacts = list(
            (
                await session.scalars(
                    select(RoutingArtifact).where(
                        RoutingArtifact.request_id.in_(req_ids)
                    )
                )
            ).all()
        )
        return requests, evals, artifacts

    @staticmethod
    def _build_daily_trends(requests: list[RoutingRequest]) -> list[dict[str, Any]]:
        buckets: dict[str, dict[str, Any]] = {}
        for r in requests:
            day = r.created_at.strftime("%Y-%m-%d")
            b = buckets.setdefault(
                day,
                {
                    "date": day,
                    "requests": 0,
                    "actual_cost": 0.0,
                    "potential_cost": 0.0,
                    "cost_savings": 0.0,
                    "lat_sum": 0.0,
                },
            )
            b["requests"] += 1
            b["actual_cost"] += r.cost
            b["potential_cost"] += r.cost_if_large
            b["cost_savings"] += r.cost_savings
            b["lat_sum"] += r.latency

        trends = []
        for day in sorted(buckets.keys()):
            b = buckets[day]
            cnt = b["requests"]
            trends.append(
                {
                    "date": day,
                    "requests": cnt,
                    "actual_cost": round(b["actual_cost"], 8),
                    "potential_cost": round(b["potential_cost"], 8),
                    "cost_savings": round(b["cost_savings"], 8),
                    "avg_latency_ms": round(b["lat_sum"] / cnt, 2) if cnt else 0.0,
                }
            )
        return trends

    async def get_routing_analytics(
        self,
        session: AsyncSession,
        *,
        router_strategy: Optional[str] = None,
    ) -> dict[str, Any]:
        """Compute accuracy, acceptable, incorrect, overrouting, underrouting, and quality scores."""
        _reqs, evals, _arts = await self._load_requests_and_evals(
            session, router_strategy=router_strategy
        )
        total = len(evals)
        correct = sum(1 for e in evals if e.result == RoutingEvaluationResult.CORRECT.value)
        acceptable = sum(
            1 for e in evals if e.result == RoutingEvaluationResult.ACCEPTABLE.value
        )
        incorrect = sum(
            1 for e in evals if e.result == RoutingEvaluationResult.INCORRECT.value
        )
        over = sum(1 for e in evals if e.is_overrouting)
        under = sum(1 for e in evals if e.is_underrouting)

        tiers = [t.value for t in ModelTier]
        matrix: dict[str, dict[str, int]] = {
            exp: {sel: 0 for sel in tiers} for exp in tiers
        }
        for e in evals:
            matrix.setdefault(e.expected_tier, {sel: 0 for sel in tiers})
            matrix[e.expected_tier][e.selected_tier] = (
                matrix[e.expected_tier].get(e.selected_tier, 0) + 1
            )

        avg_quality = (
            round(sum(e.quality_score for e in evals) / total, 4) if total > 0 else None
        )
        pct = lambda c: round((c / total) * 100.0, 2) if total > 0 else 0.0

        return {
            "total_evaluations": total,
            "correct_count": correct,
            "acceptable_count": acceptable,
            "incorrect_count": incorrect,
            "routing_accuracy_percent": pct(correct),
            "acceptable_routing_rate_percent": pct(acceptable),
            "incorrect_routing_rate_percent": pct(incorrect),
            "overrouting_count": over,
            "overrouting_rate_percent": pct(over),
            "underrouting_count": under,
            "underrouting_rate_percent": pct(under),
            "avg_quality_score": avg_quality,
            "tier_matrix": matrix,
        }

    async def get_cost_analytics(
        self,
        session: AsyncSession,
        *,
        router_strategy: Optional[str] = None,
    ) -> dict[str, Any]:
        """Compute separated `actual_cost`, `potential_cost`, `cost_savings`, `cost_lost` & breakdowns."""
        requests, _evals, _arts = await self._load_requests_and_evals(
            session, router_strategy=router_strategy
        )
        actual = round(sum(r.cost for r in requests), 8)
        potential = round(sum(r.cost_if_large for r in requests), 8)
        savings = round(sum(r.cost_savings for r in requests), 8)
        lost = round(sum(r.cost_lost for r in requests), 8)
        efficiency_pct = round((savings / potential) * 100.0, 2) if potential > 0 else 0.0

        cost_per_tier: dict[str, float] = {}
        savings_by_tier: dict[str, float] = {}
        savings_by_strategy: dict[str, float] = {}
        savings_by_model: dict[str, float] = {}

        for r in requests:
            cost_per_tier[r.selected_tier] = round(
                cost_per_tier.get(r.selected_tier, 0.0) + r.cost, 8
            )
            savings_by_tier[r.selected_tier] = round(
                savings_by_tier.get(r.selected_tier, 0.0) + r.cost_savings, 8
            )
            savings_by_strategy[r.router_strategy] = round(
                savings_by_strategy.get(r.router_strategy, 0.0) + r.cost_savings, 8
            )
            savings_by_model[r.selected_model] = round(
                savings_by_model.get(r.selected_model, 0.0) + r.cost_savings, 8
            )

        return {
            "total_requests": len(requests),
            "actual_cost": actual,
            "potential_cost": potential,
            "cost_savings": savings,
            "cost_lost": lost,
            "cost_efficiency_percent": efficiency_pct,
            "cost_if_small_total": round(sum(r.cost_if_small for r in requests), 8),
            "cost_if_medium_total": round(sum(r.cost_if_medium for r in requests), 8),
            "cost_if_large_total": potential,
            "cost_per_tier": cost_per_tier,
            "savings_by_tier": savings_by_tier,
            "savings_by_strategy": savings_by_strategy,
            "savings_by_model": savings_by_model,
            "cost_trends": self._build_daily_trends(requests),
        }

    async def get_performance_analytics(
        self,
        session: AsyncSession,
        *,
        router_strategy: Optional[str] = None,
    ) -> dict[str, Any]:
        """Compute latency distribution (Avg, Min, Max, P50, P95, P99) & error/fallback rates."""
        requests, _evals, artifacts = await self._load_requests_and_evals(
            session, router_strategy=router_strategy
        )
        total = len(requests)
        latencies = [r.latency for r in requests if r.latency > 0 or r.status == RoutingStatus.COMPLETED.value]
        avg_lat = round(sum(latencies) / len(latencies), 3) if latencies else 0.0
        min_lat = round(min(latencies), 3) if latencies else 0.0
        max_lat = round(max(latencies), 3) if latencies else 0.0

        req_ids = [r.id for r in requests]
        fb_events = (
            list(
                (
                    await session.scalars(
                        select(FallbackEvent).where(FallbackEvent.request_id.in_(req_ids))
                    )
                ).all()
            )
            if req_ids
            else []
        )

        fb_requests = sum(1 for r in requests if r.fallback_used)
        timeout_req_ids = {
            a.request_id
            for a in artifacts
            if (a.debug_data or {}).get("trigger_type") == "timeout"
        } | {f.request_id for f in fb_events if f.trigger_type == "timeout"}
        error_req_ids = {
            a.request_id
            for a in artifacts
            if (a.debug_data or {}).get("trigger_type") == "provider_error"
        } | {f.request_id for f in fb_events if f.trigger_type == "provider_error"}
        timeouts = len(timeout_req_ids)
        provider_errors = len(error_req_ids)

        tier_lat: dict[str, list[float]] = {}
        model_lat: dict[str, list[float]] = {}
        for r in requests:
            tier_lat.setdefault(r.selected_tier, []).append(r.latency)
            model_lat.setdefault(r.selected_model, []).append(r.latency)

        return {
            "total_requests": total,
            "average_latency_ms": avg_lat,
            "min_latency_ms": min_lat,
            "max_latency_ms": max_lat,
            "p50_latency_ms": compute_percentile(latencies, 50.0),
            "p95_latency_ms": compute_percentile(latencies, 95.0),
            "p99_latency_ms": compute_percentile(latencies, 99.0),
            "fallback_rate_percent": round((fb_requests / total) * 100.0, 2) if total else 0.0,
            "timeout_rate_percent": round((timeouts / total) * 100.0, 2) if total else 0.0,
            "provider_error_rate_percent": (
                round((provider_errors / total) * 100.0, 2) if total else 0.0
            ),
            "latency_by_tier": {
                k: round(sum(v) / len(v), 2) for k, v in tier_lat.items()
            },
            "latency_by_model": {
                k: round(sum(v) / len(v), 2) for k, v in model_lat.items()
            },
        }

    async def get_overview_analytics(
        self,
        session: AsyncSession,
        *,
        router_strategy: Optional[str] = None,
    ) -> dict[str, Any]:
        """Combine routing, cost, and performance KPIs for Overview Dashboard."""
        requests, _evals, _arts = await self._load_requests_and_evals(
            session, router_strategy=router_strategy
        )
        routing = await self.get_routing_analytics(session, router_strategy=router_strategy)
        cost = await self.get_cost_analytics(session, router_strategy=router_strategy)
        perf = await self.get_performance_analytics(session, router_strategy=router_strategy)

        by_tier: dict[str, int] = {}
        by_model: dict[str, int] = {}
        by_strategy: dict[str, int] = {}
        completed = 0
        failed = 0
        for r in requests:
            if r.status == RoutingStatus.COMPLETED.value:
                completed += 1
            elif r.status == RoutingStatus.FAILED.value:
                failed += 1
            by_tier[r.selected_tier] = by_tier.get(r.selected_tier, 0) + 1
            by_model[r.selected_model] = by_model.get(r.selected_model, 0) + 1
            by_strategy[r.router_strategy] = by_strategy.get(r.router_strategy, 0) + 1

        return {
            "total_requests": len(requests),
            "completed_requests": completed,
            "failed_requests": failed,
            "routing_accuracy_percent": routing["routing_accuracy_percent"],
            "acceptable_rate_percent": routing["acceptable_routing_rate_percent"],
            "incorrect_rate_percent": routing["incorrect_routing_rate_percent"],
            "overrouting_rate_percent": routing["overrouting_rate_percent"],
            "underrouting_rate_percent": routing["underrouting_rate_percent"],
            "avg_quality_score": routing["avg_quality_score"],
            "actual_cost": cost["actual_cost"],
            "potential_cost": cost["potential_cost"],
            "cost_savings": cost["cost_savings"],
            "cost_lost": cost["cost_lost"],
            "cost_efficiency_percent": cost["cost_efficiency_percent"],
            "avg_latency_ms": perf["average_latency_ms"],
            "fallback_rate_percent": perf["fallback_rate_percent"],
            "requests_by_tier": by_tier,
            "requests_by_model": by_model,
            "requests_by_strategy": by_strategy,
            "daily_trends": cost["cost_trends"],
        }

    async def create_snapshot(
        self,
        session: AsyncSession,
        *,
        snapshot_type: str,
        scope_key: str = "global",
    ) -> AnalyticsSnapshot:
        """Compute and persist a point-in-time analytics snapshot for routing/cost/performance."""
        strategy = None if scope_key == "global" else scope_key
        if snapshot_type == "routing":
            payload = await self.get_routing_analytics(session, router_strategy=strategy)
        elif snapshot_type == "cost":
            payload = await self.get_cost_analytics(session, router_strategy=strategy)
        elif snapshot_type == "performance":
            payload = await self.get_performance_analytics(session, router_strategy=strategy)
        else:
            raise ValueError(f"Unsupported snapshot_type '{snapshot_type}'.")

        snap = AnalyticsSnapshot(
            snapshot_id=str(uuid.uuid4()),
            snapshot_type=snapshot_type,
            scope_key=scope_key,
            payload=payload,
            computed_at=utc_now(),
        )
        session.add(snap)
        await session.commit()
        await session.refresh(snap)
        return snap

    async def list_snapshots(
        self,
        session: AsyncSession,
        *,
        snapshot_type: Optional[str] = None,
        scope_key: Optional[str] = None,
    ) -> list[AnalyticsSnapshot]:
        """List stored analytics snapshots newest-first."""
        stmt = select(AnalyticsSnapshot)
        if snapshot_type:
            stmt = stmt.where(AnalyticsSnapshot.snapshot_type == snapshot_type)
        if scope_key:
            stmt = stmt.where(AnalyticsSnapshot.scope_key == scope_key)
        stmt = stmt.order_by(AnalyticsSnapshot.computed_at.desc(), AnalyticsSnapshot.id.desc())
        return list((await session.scalars(stmt)).all())
