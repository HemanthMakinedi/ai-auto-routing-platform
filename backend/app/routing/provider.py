"""Execution provider abstraction supporting deterministic mock, fault injection, and OpenAI-compatible HTTP calls."""

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal, Optional

import httpx

from app.core.config import Settings, get_settings
from app.core.security import scrub_secrets
from app.routing.base import CandidateModelSpec

FaultType = Literal["timeout", "rate_limit", "provider_error", "slow_response"]


class ProviderError(Exception):
    """Base execution error emitted by an LLM provider."""

    def __init__(self, message: str, trigger_type: str = "provider_error") -> None:
        super().__init__(scrub_secrets(message))
        self.trigger_type = trigger_type


class ProviderTimeoutError(ProviderError):
    """Raised on provider timeout fault."""

    def __init__(self, message: str = "Provider request timed out.") -> None:
        super().__init__(message, trigger_type="timeout")


class ProviderRateLimitError(ProviderError):
    """Raised on provider HTTP 429 / rate limit fault."""

    def __init__(self, message: str = "Provider rate limit exceeded.") -> None:
        super().__init__(message, trigger_type="rate_limit")


@dataclass(frozen=True)
class ExecutionResult:
    """Normalized execution output from any model provider."""

    model_name: str
    provider: str
    tier: str
    response_text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    source: str


class BaseExecutionProvider(ABC):
    """Provider-independent execution contract."""

    @abstractmethod
    async def execute(
        self,
        *,
        query: str,
        model: CandidateModelSpec,
        timeout_seconds: float,
        simulate_fault: Optional[FaultType] = None,
    ) -> ExecutionResult:
        """Execute query against the selected model."""


class MockExecutionProvider(BaseExecutionProvider):
    """Deterministic zero-cost execution provider with configurable fault simulation."""

    def __init__(self, *, slow_delay_seconds: float = 0.05) -> None:
        self._slow_delay = slow_delay_seconds

    async def execute(
        self,
        *,
        query: str,
        model: CandidateModelSpec,
        timeout_seconds: float,
        simulate_fault: Optional[FaultType] = None,
    ) -> ExecutionResult:
        if simulate_fault == "timeout":
            raise ProviderTimeoutError(
                f"Simulated timeout calling {model.provider}/{model.model_name} (limit {timeout_seconds}s)."
            )
        if simulate_fault == "rate_limit":
            raise ProviderRateLimitError(
                f"Simulated rate limit calling {model.provider}/{model.model_name}."
            )
        if simulate_fault == "provider_error":
            raise ProviderError(
                f"Simulated upstream 500 error from {model.provider}/{model.model_name}.",
                trigger_type="provider_error",
            )

        extra_latency_ms = 0.0
        if simulate_fault == "slow_response":
            await asyncio.sleep(self._slow_delay)
            extra_latency_ms = round(max(450.0, self._slow_delay * 1000.0), 2)

        input_tokens = max(8, int(len(query.split()) * 1.4))
        output_tokens = 24 if model.tier == "small" else (64 if model.tier == "medium" else 140)
        latency_ms = round(model.estimated_latency_ms + extra_latency_ms, 2)

        return ExecutionResult(
            model_name=model.model_name,
            provider=model.provider,
            tier=model.tier,
            response_text=(
                f"[{model.tier.upper()}:{model.model_name}] Processed query "
                f"({len(query)} chars) deterministically in {latency_ms:.1f}ms."
            ),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            source="mock",
        )


class OpenAICompatibleProvider(BaseExecutionProvider):
    """Live HTTPX provider targeting an OpenAI-compatible `/chat/completions` endpoint."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self._settings = settings or get_settings()

    async def execute(
        self,
        *,
        query: str,
        model: CandidateModelSpec,
        timeout_seconds: float,
        simulate_fault: Optional[FaultType] = None,
    ) -> ExecutionResult:
        if simulate_fault is not None:
            return await MockExecutionProvider().execute(
                query=query,
                model=model,
                timeout_seconds=timeout_seconds,
                simulate_fault=simulate_fault,
            )

        if not self._settings.llm_api_key:
            raise ProviderError(
                "Live provider execution requires LLM_API_KEY configuration.",
                trigger_type="provider_error",
            )

        start = time.perf_counter()
        url = f"{self._settings.llm_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": model.model_name,
            "messages": [{"role": "user", "content": query}],
        }
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"Upstream timeout: {exc}") from exc
        except httpx.RequestError as exc:
            raise ProviderError(f"Network error: {exc}", trigger_type="provider_error") from exc

        if resp.status_code == 429:
            raise ProviderRateLimitError("Upstream HTTP 429 rate limit.")
        if resp.status_code >= 400:
            raise ProviderError(
                f"Upstream HTTP {resp.status_code}: {resp.text[:200]}",
                trigger_type="provider_error",
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise ProviderError(
                "Upstream returned an invalid JSON response.",
                trigger_type="provider_error",
            ) from exc

        if not isinstance(data, dict):
            raise ProviderError(
                "Upstream returned an unexpected response structure.",
                trigger_type="provider_error",
            )
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError(
                "Upstream response did not contain any completion choices.",
                trigger_type="provider_error",
            )
        choice = choices[0]
        message = choice.get("message") if isinstance(choice, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ProviderError(
                "Upstream completion content was missing or invalid.",
                trigger_type="provider_error",
            )
        usage = data.get("usage") or {}
        if not isinstance(usage, dict):
            usage = {}
        try:
            input_tokens = max(0, int(usage.get("prompt_tokens") or 0))
            output_tokens = max(0, int(usage.get("completion_tokens") or 0))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ProviderError(
                "Upstream returned invalid token usage metadata.",
                trigger_type="provider_error",
            ) from exc
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        return ExecutionResult(
            model_name=model.model_name,
            provider=model.provider,
            tier=model.tier,
            response_text=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            source="openai_compatible",
        )
