# AI Auto-Routing Platform (Project 3)

> **Executive Summary:** A **heuristic LLM query-complexity classification and model-routing platform** for exploring trade-offs among estimated cost, latency, and routing quality. A deterministic feature extractor and weighted rules classify prompts into `simple` / `medium` / `complex` tiers. Pluggable `RuleBased`, `Scoring`, and `Hybrid` routers select among configured `small` / `medium` / `large` model tiers. The platform includes observational **Shadow Routing**, configurable fallback recovery, offline workload simulation against an `always_large_model` baseline, and a 7-stage interactive Trace Explorer. Verification documented in the repository includes **33 backend tests at 95% coverage**, **7 Vitest tests**, and **1 Playwright E2E test**.

Deterministic feature-based query complexity classification, multi-strategy model routing (`RuleBased`, `Scoring`, `Hybrid`), shadow routing comparison, fallback recovery, offline baseline simulation (`100` / `500` / `1000` requests vs `always_large_model`), and A/B strategy experimentation built with **FastAPI**, **SQLAlchemy**, **Alembic**, **React**, **TypeScript**, and **Recharts**.

### Problem Statement
Routing every query to a large model can increase cost for requests that may be handled by smaller models. At the same time, overly simple routing rules can send demanding prompts to models that are not suitable for them. **AI Auto-Routing Platform** explores this trade-off with explainable, deterministic feature-based classification, configurable routing strategies, observational shadow comparisons, tier-escalation fallbacks, and offline baseline simulation.

> **Scope & measurement note:** The classifier is a deterministic, keyword/feature-based weighted heuristic—not a trained ML model. The default provider is a deterministic mock; live execution is optional and requires an OpenAI-compatible endpoint and API key. Cost and latency comparisons depend on configured model pricing/latency and token estimates or provider-reported usage. Offline simulator results are simulated comparisons, not measurements from production traffic. Docker Compose files are included, but container build/runtime validation is not claimed here.

> **Portfolio Scope:** Standalone repository dedicated exclusively to **Project 3 (AI Auto-Routing Platform)** — cleanly separated from **Project 1 (LLMOps Platform)** and **Project 2 (Agent Evaluation Platform)**.

---

## Core Capabilities

- **Dynamic Model Registry:** Runtime CRUD + instant `enable` / `disable` controls across `small`, `medium`, and `large` model tiers with per-million-token pricing, context windows, and latency classes.
- **Explainable Complexity Classification:** `FeatureExtractor` + `ComplexityClassifier` computes length, reasoning, constraint, and output-format feature contributions into `simple` / `medium` / `complex` tiers with human-readable explanations.
- **Pluggable Routing Engine (`BaseRouter`):** `RuleBasedRouter`, `ScoringRouter`, and `HybridRouter` return normalized `RoutingDecision` payloads and persist candidate scores + rejection reasons.
- **Cost Optimization Engine:** Computes `cost_if_small`, `cost_if_medium`, `cost_if_large`, `actual_cost`, `cost_savings`, `cost_lost`, and `cost_efficiency` per request, tier, strategy, and model.
- **Observational Shadow Routing:** Evaluates a shadow router concurrently without altering user responses, recording `agreement`, `tier_difference`, `model_difference`, `cost_delta`, and `latency_delta`.
- **Fallback Recovery Engine:** Handles `timeout`, `rate_limit`, and `provider_error` using `retry`, same-tier `alternative_model`, or `escalate_tier`, classifying outcomes as `recovered`, `partially_recovered`, or `failed`.
- **Offline Simulator (`100` / `500` / `1000` Requests):** Executes deterministic offline workloads against `always_large_model` with persisted `classification_outputs`, `routing_decisions`, and `candidate_scores` trace snapshots.
- **Experiment Lab & Versioned Datasets:** Run and compare `RuleBased`, `Scoring`, and `Hybrid` strategies with `accuracy_delta`, `cost_delta`, `latency_delta`, `quality_delta`, `fallback_delta`, and `winner` verdicts.
- **Visual Trace Explorer:** Step-by-step interactive timeline (`Query → Features → Complexity Classification → Router Scoring → Selected Tier → Fallback → Result`) with Play/Pause/Step replay and expandable payload inspection.
- **Security & Secret Redaction:** Automatic scrubbing (`Bearer ...`, `sk-...`, inline `api_key`/`password`) across stored requests, responses, artifacts, audit logs, and JSON logs.

---

## System Architecture

![AI Auto-Routing Platform Architecture](docs/diagrams/architecture.png)

```mermaid
flowchart LR
    UI["React + Vite + Recharts UI"] --> API["FastAPI REST Layer (/api/v1)"]
    API --> Orch["Routing Orchestrator"]
    Orch --> Cls["Feature Extractor & Complexity Classifier"]
    Orch --> Rtr["RouterRegistry (RuleBased | Scoring | Hybrid)"]
    Orch --> Prov["Execution Provider (Mock Fault Injection | OpenAI-Compatible)"]
    Orch --> FB["Fallback Engine (Retry | Peer | Escalate)"]
    Orch --> Shd["Shadow Router (Observational Diffs)"]
    Orch --> Eval["Routing Evaluation & Cost Savings"]
    API --> Sim["Offline Simulator (vs always_large_model)"]
    API --> Exp["Experiment Lab & Versioned Datasets"]
    Orch & Sim & Exp --> DB[("SQLAlchemy Async ORM\nSQLite / PostgreSQL")]
```

Detailed documentation:
- [System Architecture](docs/architecture.md)
- [Routing & Execution Lifecycle](docs/routing-flow.md)
- [Database Schema & ERD](docs/database-schema.md)
- [Deployment Guide](docs/deployment.md)
- [Testing & Coverage Report](docs/testing.md)

---

## Quickstart

### 1. Local Development (SQLite + Mock Provider)

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows (or: source .venv/bin/activate)
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` (UI) and `http://127.0.0.1:8000/docs` (Swagger API docs).

### 2. Containerized Deployment (Docker Compose + PostgreSQL)

```bash
cp .env.example .env
docker compose up --build -d
```

See [docs/deployment.md](docs/deployment.md) for all environment variables and health/readiness probes.

---

## API Quick Reference & Example

| Domain | Endpoints |
| --- | --- |
| **Routing** | `POST /api/v1/route`, `GET /api/v1/route`, `GET /api/v1/route/{id}` |
| **Classification** | `POST /api/v1/classify`, `POST /api/v1/classify/benchmark` |
| **Models Registry** | `GET /api/v1/models`, `POST /api/v1/models`, `PUT /api/v1/models/{id}`, `POST /api/v1/models/{id}/enable`, `POST /api/v1/models/{id}/disable` |
| **Evaluation & Shadow** | `GET /api/v1/evaluations`, `GET /api/v1/evaluations/{id}`, `GET /api/v1/shadow`, `GET /api/v1/shadow/{id}`, `GET /api/v1/shadow/analytics` |
| **Fallbacks** | `GET /api/v1/fallbacks` |
| **Simulator & Datasets** | `POST /api/v1/simulations/run`, `GET /api/v1/simulations`, `GET /api/v1/simulations/{id}`, `GET/POST/PUT /api/v1/datasets`, `GET /api/v1/datasets/{id}/export` |
| **Experiments & Analytics** | `POST/GET /api/v1/experiments`, `GET /api/v1/experiments/compare`, `GET /api/v1/analytics/{overview,cost,performance,routing}` |
| **Health** | `GET /health`, `GET /ready` |

Example request:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/route \
  -H "Content-Type: application/json" \
  -d '{"query":"Translate hello to Spanish","router_strategy":"hybrid","shadow_router":"rule_based","expected_tier":"small"}'
```

---

## Dashboard Screenshots

### Overview Dashboard
![Overview Dashboard](docs/screenshots/overview-dashboard.png)
*Displays Total Requests, Routing Accuracy, Total Cost Savings, Average Latency, routing distribution charts, and daily cost/latency trends.*

### Routing Playground
![Routing Playground](docs/screenshots/routing-playground.png)
*Interactive prompt submission with primary/shadow strategy selectors, expected-tier override, fault injection (`timeout`, `rate_limit`, `provider_error`), and instant trace deep-linking.*

### Trace Explorer
![Trace Explorer](docs/screenshots/trace-explorer.png)
*Visual 7-stage replayable timeline (`Query → Features → Complexity Classification → Router Scoring → Selected Tier → Fallback → Result`) with expandable JSON snapshots.*

### Routing Analytics
![Routing Analytics](docs/screenshots/routing-analytics.png)
*Correct, Acceptable, Incorrect, Overrouting, and Underrouting breakdowns alongside P50/P95/P99 latency and per-strategy savings.*

### Simulator
![Simulator Dashboard](docs/screenshots/simulator-dashboard.png)
*Offline `100` / `500` / `1000` request replay showing tier distribution, quality impact, and cost/latency savings vs the `always_large_model` baseline.*

### Experiment Lab
![Experiment Lab](docs/screenshots/experiment-lab.png)
*Multi-strategy benchmarking (`RuleBased`, `Scoring`, `Hybrid`) and side-by-side Experiment A vs Experiment B delta visualization.*

### Shadow Routing
![Shadow Routing](docs/screenshots/shadow-routing.png)
*Agreement rate, tier drift, model drift, and side-by-side Actual vs Shadow route comparison cards with cost/latency deltas.*

### Fallback Analytics
![Fallback Analytics](docs/screenshots/fallback-analytics.png)
*Recovery outcomes (`recovered`, `partially_recovered`, `failed`), trigger breakdown charts, and recovery latency log.*

---

## Verification Summary

| Suite | Result | Notes |
| --- | --- | --- |
| **Backend Tests & Coverage** | **33 passed**, `0` failed | **95%** statement coverage (`2,735` stmts, `145` missed) across unit, lifecycle integration, negative, security, concurrency (`10`/`50`), and simulator replay specs |
| **Frontend Build** | Passed | `tsc -b && vite build` (`0` TypeScript errors) |
| **Frontend Unit Tests (Vitest)** | **7 passed**, `0` failed | Covers all 9 frontend pages and mocked API error/empty/loading states |
| **Browser E2E Tests (Playwright)** | **1 passed**, `0` failed | Verified full lifecycle (`Model Registry → Playground → Visual Trace Timeline → Shadow → Fallback → Analytics → Simulator → Experiments → Overview`) against live FastAPI + SQLite + Vite servers |

---

## Final Acceptance Checklist

- [x] **Phase 1–2:** Separate `ai-auto-routing-platform` repository, environment-driven config (`.env.example`), JSON logging, secret redaction, 15 SQLAlchemy models + Alembic migrations + seed data + `/health` & `/ready`.
- [x] **Phase 3–4:** Dynamic `models_registry`, `BaseRouter` (`RuleBasedRouter`, `ScoringRouter`, `HybridRouter`), immutable completed routes, `FeatureExtractor`, `ComplexityClassifier` (`simple`/`medium`/`complex`), feature snapshots, and explanations.
- [x] **Phase 5:** `RoutingEvaluationEngine` (`correct`/`acceptable`/`incorrect`, `overrouting`, `underrouting`, `quality_score`), cost baseline (`actual_cost`, `potential_cost`, `cost_savings`, `cost_lost`), and `AnalyticsSnapshot` support.
- [x] **Phase 6:** Observational Shadow Routing (`agreement`, `tier_difference`, `model_difference`, `cost_delta`, `latency_delta`), Fallback Engine (`retry`, `alternative_model`, `escalate_tier`; `recovered`/`partially_recovered`/`failed`), Offline Simulator (`100`/`500`/`1000` requests vs `always_large_model` with trace persistence), Dataset Versioning/Export, and Experiment Framework (`RuleBased` vs `Scoring` vs `Hybrid` deltas).
- [x] **Phase 7–8:** Complete React + TypeScript + Tailwind + Recharts dashboard (9 pages including Visual 7-Stage Trace Explorer), live Vite proxy integration, backend lifecycle integration tests, and passing Playwright browser validation.
- [x] **Phase 9–10:** **95%** backend coverage (>90% target), negative/security/concurrency/simulator replay hardening, Dockerfiles & Docker Compose, Mermaid architecture/flow/ERD diagrams, and full `docs/` suite.

---

## Final Gap Analysis

| Category | Current Capabilities | Current Limitations | Recommended Future Enhancements |
| --- | --- | --- | --- |
| **Classification Engine** | Deterministic multi-feature weighted scorer (`length`, `reasoning`, `constraints`, `output format`) with sub-millisecond latency and full explainability | Heuristic/keyword signals rather than learned embeddings can miss subtle domain difficulty cues | Plug in a lightweight calibrated embedding/BERT classifier behind the existing classifier interface while preserving feature contribution logs |
| **Provider Execution** | Deterministic `MockExecutionProvider` (with fault injection) + live `OpenAICompatibleProvider` | Live HTTP upstream calls require `LLM_API_KEY` and rely on single-endpoint OpenAI `/chat/completions` formatting | Add native adapters for Anthropic/Gemini REST schemas and streaming SSE token latency measurement |
| **Database & Deployment** | Alembic + async SQLAlchemy supporting SQLite (dev) & PostgreSQL (`psycopg`, prod) with multi-stage `backend.Dockerfile`, `frontend.Dockerfile`, and `docker-compose.yml` | Docker image builds and Compose runtime startup were authored and checked statically; local container build execution requires a host Docker daemon | Run `docker compose up --build` in CI (GitHub Actions) to build and smoke-test containers on every PR |
| **Security & Access Control** | Recursive credential redaction in prompts, artifacts, audit logs, and structured JSON logs; CORS & Pydantic validation | No user authentication/RBAC layer on admin Model Registry or Experiment endpoints | Add JWT / API-key RBAC middleware for production multi-tenant deployments |

---

## Project Structure

```text
ai-auto-routing-platform/
├── backend/
│   ├── alembic/                  # Migrations covering 15 relational tables
│   ├── app/
│   │   ├── api/v1/               # Routing, classification, models, evaluations, shadow, fallbacks, sim, experiments
│   │   ├── classification/       # FeatureExtractor & weighted ComplexityClassifier
│   │   ├── engines/              # EvaluationEngine, ShadowRoutingEngine, FallbackEngine
│   │   ├── models/               # Registry, routing requests/artifacts, shadow, fallbacks, experiments, sim
│   │   ├── routing/              # BaseRouter, RuleBasedRouter, ScoringRouter, HybridRouter, Registry
│   │   └── services/             # Orchestration, SimulatorService, ExperimentService, Analytics, Audit
│   └── tests/                    # 33 pytest suites (classification, engines, integration, security, concurrency)
├── frontend/                     # 9 React + TypeScript + Recharts pages + Vitest + Playwright E2E
├── docker/                       # Non-root backend Dockerfile, frontend Dockerfile, Nginx proxy
├── docs/                         # Architecture, Routing Flow, Schema ERD, Deployment, Testing, Screenshots
├── docker-compose.yml            # Postgres 16 + FastAPI Backend + Nginx Frontend
├── LICENSE
└── README.md
```

---

## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.
