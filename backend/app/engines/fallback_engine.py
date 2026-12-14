"""Fallback Engine supporting timeout retries, tier escalation, and alternative model recovery."""

import time
from dataclasses import dataclass
from typing import Optional

from app.models.enums import FallbackAction, FallbackOutcome, ModelStatus, ModelTier
from app.core.security import scrub_secrets
from app.routing.base import TIER_ORDER, CandidateModelSpec
from app.routing.provider import (
    BaseExecutionProvider,
    ExecutionResult,
    FaultType,
    ProviderError,
)


@dataclass(frozen=True)
class FallbackRecoveryResult:
    """Outcome of a FallbackEngine recovery execution attempt."""

    trigger_type: str
    action_taken: FallbackAction
    outcome: FallbackOutcome
    reason: str
    original_model: str
    fallback_model: str
    fallback_spec: CandidateModelSpec
    recovery_success: bool
    recovery_latency_ms: float
    execution_result: Optional[ExecutionResult] = None
    error_message: Optional[str] = None


class FallbackEngine:
    """Selects and executes recovery models upon timeout, rate limit, or provider failure."""

    def _select_candidate(
        self,
        *,
        trigger_type: str,
        failed_model: CandidateModelSpec,
        candidates: list[CandidateModelSpec],
    ) -> tuple[FallbackAction, CandidateModelSpec, str]:
        enabled = [c for c in candidates if c.status == ModelStatus.ENABLED.value]
        same_tier_peers = sorted(
            [
                c
                for c in enabled
                if c.tier == failed_model.tier and c.model_id != failed_model.model_id
            ],
            key=lambda c: (c.cost_per_million_tokens, c.estimated_latency_ms),
        )
        cur_rank = TIER_ORDER.get(failed_model.tier, 0)
        higher_tier = sorted(
            [c for c in enabled if TIER_ORDER.get(c.tier, 0) > cur_rank],
            key=lambda c: (TIER_ORDER.get(c.tier, 0), c.cost_per_million_tokens),
        )

        if trigger_type == "timeout":
            return (
                FallbackAction.RETRY,
                failed_model,
                f"Retried '{failed_model.model_name}' after timeout fault.",
            )

        if trigger_type == "rate_limit":
            if same_tier_peers:
                peer = same_tier_peers[0]
                return (
                    FallbackAction.ALTERNATIVE_MODEL,
                    peer,
                    f"Switched from rate-limited '{failed_model.model_name}' to same-tier peer '{peer.model_name}'.",
                )
            if higher_tier:
                esc = higher_tier[0]
                return (
                    FallbackAction.ESCALATE_TIER,
                    esc,
                    f"Escalated from '{failed_model.tier}' to '{esc.tier}' ('{esc.model_name}') after rate limit.",
                )

        # provider_error or fallback exhausted
        if higher_tier:
            esc = higher_tier[0]
            return (
                FallbackAction.ESCALATE_TIER,
                esc,
                f"Escalated tier from '{failed_model.model_name}' ({failed_model.tier}) to '{esc.model_name}' ({esc.tier}) due to {trigger_type}.",
            )
        if same_tier_peers:
            peer = same_tier_peers[0]
            return (
                FallbackAction.ALTERNATIVE_MODEL,
                peer,
                f"Routed to peer model '{peer.model_name}' after {trigger_type}.",
            )

        return (
            FallbackAction.RETRY,
            failed_model,
            f"Retried '{failed_model.model_name}' as sole eligible model after {trigger_type}.",
        )

    async def recover(
        self,
        *,
        query: str,
        trigger_type: str,
        failed_model: CandidateModelSpec,
        candidates: list[CandidateModelSpec],
        provider: BaseExecutionProvider,
        timeout_seconds: float,
        simulate_fallback_fault: Optional[FaultType] = None,
    ) -> FallbackRecoveryResult:
        """Execute fallback recovery and classify outcome (`recovered`, `partially_recovered`, `failed`)."""
        action, target_spec, reason = self._select_candidate(
            trigger_type=trigger_type,
            failed_model=failed_model,
            candidates=candidates,
        )

        start = time.perf_counter()
        try:
            exec_res = await provider.execute(
                query=query,
                model=target_spec,
                timeout_seconds=timeout_seconds,
                simulate_fault=simulate_fallback_fault,
            )
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            # Track simulated or measured recovery latency meaningfully
            recovery_latency = round(max(elapsed_ms, target_spec.estimated_latency_ms * 0.25), 2)

            outcome = (
                FallbackOutcome.PARTIALLY_RECOVERED
                if action == FallbackAction.ESCALATE_TIER
                else FallbackOutcome.RECOVERED
            )
            return FallbackRecoveryResult(
                trigger_type=trigger_type,
                action_taken=action,
                outcome=outcome,
                reason=scrub_secrets(reason),
                original_model=failed_model.model_name,
                fallback_model=target_spec.model_name,
                fallback_spec=target_spec,
                recovery_success=True,
                recovery_latency_ms=recovery_latency,
                execution_result=exec_res,
            )
        except ProviderError as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return FallbackRecoveryResult(
                trigger_type=trigger_type,
                action_taken=action,
                outcome=FallbackOutcome.FAILED,
                reason=scrub_secrets(f"{reason} Recovery attempt also failed: {exc}"),
                original_model=failed_model.model_name,
                fallback_model=target_spec.model_name,
                fallback_spec=target_spec,
                recovery_success=False,
                recovery_latency_ms=elapsed_ms,
                error_message=scrub_secrets(str(exc)),
            )
