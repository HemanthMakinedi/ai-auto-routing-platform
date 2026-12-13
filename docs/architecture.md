# System Architecture — AI Auto-Routing Platform

The **AI Auto-Routing Platform** separates query classification, routing strategy evaluation, fallback recovery, shadow routing, offline simulation, experiment tracking, and analytical persistence behind clean FastAPI service boundaries and a React dashboard.

---

## High-Level Architecture

```mermaid
flowchart TD
    UI["React + TypeScript + Recharts UI"] -->|"/api/v1/* (Vite / Nginx Proxy)"| API["FastAPI API Layer"]

    subgraph Backend["Backend Services (FastAPI / Python 3.11+)"]
        API --> Orch["RoutingOrchestratorService"]
        API --> ModelSvc["ModelRegistryService"]
        API --> SimSvc["SimulatorService (Offline Baseline)"]
        API --> ExpSvc["ExperimentService (A/B Comparison)"]
        API --> DsSvc["DatasetService (Versioned Cases)"]
        API --> AnaSvc["AnalyticsService (Cost, Perf, Quality)"]

        Orch --> Cls["FeatureExtractor + ComplexityClassifier"]
        Orch --> Routers["RouterRegistry"]

        subgraph Strategies["Pluggable BaseRouter Strategies"]
            Routers --> RB["RuleBasedRouter"]
            Routers --> SC["ScoringRouter"]
            Routers --> HY["HybridRouter"]
        end

        Orch --> Shadow["ShadowRoutingEngine (Observational)"]
        Orch --> Eval["RoutingEvaluationEngine"]
        Orch --> Fb["FallbackEngine (Retry / Peer / Escalate)"]
        Orch --> Prov["Execution Provider Layer"]

        Prov --> Mock["MockExecutionProvider + Fault Injection"]
        Prov --> OpenAI["OpenAICompatibleProvider"]
    end

    Orch --> DB[("SQLAlchemy Async ORM\nSQLite (Dev) / PostgreSQL (Prod)")]
    ModelSvc --> DB
    SimSvc --> DB
    ExpSvc --> DB
    DsSvc --> DB
    AnaSvc --> DB
```

---

## Core Architectural Boundaries

| Component | Module | Responsibility |
| --- | --- | --- |
| **API Layer** | `backend/app/api/v1/` | Typed FastAPI Pydantic validation, pagination, HTTP error mapping, and `/health` + `/ready` probes |
| **Classification Engine** | `backend/app/classification/` | Deterministic `FeatureExtractor` (length, reasoning cues, constraints, output format) & `ComplexityClassifier` (`simple` / `medium` / `complex` + contributions + explanation) |
| **Routing Engine** | `backend/app/routing/` | Unified `BaseRouter` interface returning `RoutingDecision` across `RuleBasedRouter`, `ScoringRouter`, and `HybridRouter` with candidate scoring & rejection reasons |
| **Execution Providers** | `backend/app/routing/provider.py` | `MockExecutionProvider` (deterministic + fault simulation for `timeout`, `rate_limit`, `provider_error`, `slow_response`) and `OpenAICompatibleProvider` |
| **Fallback Engine** | `backend/app/engines/fallback_engine.py` | Handles primary failures using `retry`, same-tier `alternative_model`, or `escalate_tier` and classifies outcomes (`recovered`, `partially_recovered`, `failed`) |
| **Shadow Engine** | `backend/app/engines/shadow_engine.py` | Evaluates an observational shadow router alongside the primary route without affecting user response, recording `agreement`, `tier_difference`, `model_difference`, `cost_delta`, `latency_delta` |
| **Evaluation & Cost Engine** | `backend/app/engines/evaluation_engine.py`, `routing_service.py` | Classifies routing outcome (`correct`, `acceptable`, `incorrect`), detects `overrouting` / `underrouting`, and computes `cost_if_small`, `cost_if_medium`, `cost_if_large`, `cost_savings`, `cost_lost` |
| **Simulator & Experiments** | `backend/app/services/simulator_service.py`, `experiment_service.py` | Offline 100/500/1000-request replay vs `always_large_model` with trace persistence, plus multi-strategy experiment comparison deltas |
| **Security & Redaction** | `backend/app/core/security.py`, `logging.py` | JSON structured logging (`JsonFormatter`) and recursive credential scrubbing (`Bearer`, `sk-...`, inline `api_key`/`password`) before persistence and log emission |
