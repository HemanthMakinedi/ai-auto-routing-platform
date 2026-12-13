# Routing & Execution Lifecycle — AI Auto-Routing Platform

Every incoming `POST /api/v1/route` query transitions through an explicit state machine (`created` -> `classified` -> `routed` -> `executed` / `fallback_triggered` -> `completed` / `failed`), producing replayable artifacts for the **Routing Trace Explorer**.

---

## End-to-End Routing Flow

```mermaid
flowchart TD
    Start["1. User Submits Query"] --> Scrub["Scrub Secrets & Load RoutingConfig"]
    Scrub --> Feat["2. Feature Extraction\n(word_count, reasoning cues, constraints, output type)"]
    Feat --> Classify["3. Complexity Classification\nScore 0..1 -> simple / medium / complex + explanation"]
    Classify --> Route["4. Routing Engine (RuleBased / Scoring / Hybrid)\nScore enabled registry models + record rejection_reasons"]
    Route --> Exec["5. Execute Selected Model"]

    Exec -->|Success| Cost["Compute Cost Savings vs Small/Medium/Large"]
    Exec -->|Fault: timeout / rate_limit / provider_error| FB["6. Fallback Engine"]

    FB -->|timeout| Retry["Action: retry"]
    FB -->|rate_limit| Peer["Action: alternative_model"]
    FB -->|provider_error| Esc["Action: escalate_tier"]

    Retry -->|Recovered| Cost
    Peer -->|Recovered| Cost
    Esc -->|Recovered| Cost
    Retry -->|Failed| FailState["Status: failed\nOutcome: failed"]
    Peer -->|Failed| FailState
    Esc -->|Failed| FailState

    Cost --> Shadow["Observational Shadow Router\nCompute agreement, tier_diff, model_diff, cost_delta, latency_delta"]
    FailState --> Shadow
    Shadow --> Eval["Routing Evaluation\ncorrect / acceptable / incorrect + overrouting / underrouting"]
    Eval --> Persist["7. Persist Request, Decision, Artifact & Immutable Trace"]
```

---

## Step-by-Step Lifecycle Breakdown

1. **Ingress & Sanitization:** Incoming queries are scrubbed via `scrub_secrets(...)`, active `RoutingConfig` weights (`cost_weight`, `latency_weight`, `quality_weight`, `confidence_threshold`) are resolved, and a unique UUID `request_id` is generated.
2. **Feature Extraction & Classification:** `FeatureExtractor` extracts deterministic lexical and structural features (`word_count`, `char_count`, `sentence_count`, `reasoning_score`, `constraint_count`, `output_complexity`, `estimated_tokens`), which `ComplexityClassifier` converts into a weighted `complexity_score` (`0.0–1.0`), `ComplexityTier` (`simple`, `medium`, `complex`), `confidence_score`, and human-readable explanation.
3. **Strategy Routing:** `RouterRegistry` dispatches to `RuleBasedRouter`, `ScoringRouter`, or `HybridRouter`. Each enabled model in `models_registry` is scored against configured weights, capturing `candidate_scores` and `rejection_reasons` into `routing_artifacts`.
4. **Execution & Fault Fallback:** The selected model executes asynchronously. On `timeout`, `rate_limit`, or `provider_error`, `FallbackEngine` attempts `retry`, `alternative_model` (same-tier peer), or `escalate_tier` (higher tier) and logs `recovered`, `partially_recovered`, or `failed`.
5. **Shadow Routing & Evaluation:** If `enable_shadow=true`, the shadow router runs purely observationally and stores `ShadowDecision` (`agreement`, `tier_difference`, `model_difference`, `cost_delta`, `latency_delta`). `RoutingEvaluationEngine` grades `expected_tier` vs `selected_tier` (`correct`, `acceptable`, `incorrect`) and flags `overrouting` or `underrouting`.
6. **Immutability:** Completed `routing_requests` records are protected by ORM/service lifecycle invariants so post-completion trace snapshots remain auditable.

---

## Trace Explorer Sequence Diagram

```mermaid
sequenceDiagram
    participant U as Frontend UI
    participant API as FastAPI (/api/v1/route)
    participant Cls as ComplexityClassifier
    participant Rtr as Active Router + Shadow Router
    participant Prv as Execution Provider + Fallback
    participant DB as SQLite / PostgreSQL

    U->>API: POST /api/v1/route (query, strategy, shadow_router)
    API->>Cls: classify(scrubbed_query)
    Cls-->>API: features, score, tier, explanation
    API->>Rtr: route(context, enabled_models)
    Rtr-->>API: selected_model, candidate_scores, rejection_reasons
    API->>Prv: execute(selected_model)
    alt Fault Triggered
        Prv->>Prv: FallbackEngine.recover(retry / peer / escalate)
    end
    Prv-->>API: latency_ms, tokens, cost, fallback_events
    API->>Rtr: evaluate_shadow(shadow_strategy)
    API->>DB: Persist Request, Decision, Eval, Shadow, Fallback, Artifact
    DB-->>U: Return RequestDetailResponse + 7-Stage Visual Trace
```
