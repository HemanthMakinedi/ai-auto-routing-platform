# Testing & Verification Guide — AI Auto-Routing Platform

This document describes the testing strategy, suites, security/concurrency verification, and measured coverage across the **AI Auto-Routing Platform**.

---

## 1. Test Pyramid & Suites

| Layer | Runner | Location | Purpose |
| --- | --- | --- | --- |
| **Backend Unit & API** | `pytest` + `pytest-asyncio` | `backend/tests/` | Schema/Alembic checks, health/readiness probes, feature extraction, complexity classification, routing engines (`RuleBased`, `Scoring`, `Hybrid`), evaluation & cost analytics, shadow routing, fallback recovery, offline simulations, datasets, and experiments |
| **Backend Integration** | `pytest` | `backend/tests/test_phase8_integration.py` | End-to-end DB + FastAPI verification (`Model Registry -> Classification -> Routing -> Shadow -> Fallback -> Evaluation -> Analytics`, simulator trace persistence, and 3-strategy experiment A/B deltas) |
| **Negative & Security Hardening** | `pytest` | `backend/tests/test_phase9_negative_and_security.py` | Invalid tiers, disabled models, invalid strategies, duplicate/missing dataset & experiment versions, missing routing configs, missing shadow routers, API key redaction, JSON log scrubbing, and artifact sanitization |
| **Concurrency & Simulator Replay** | `pytest` | `backend/tests/test_phase9_concurrency_and_sim_integrity.py` | Concurrent request execution (`10` and `50` parallel `/api/v1/route` requests) and deterministic simulator dataset export/reload replay verification |
| **Frontend Component & Flow** | `vitest` + Testing Library | `frontend/src/test/App.test.tsx` | All 9 UI views wired to typed `apiClient` contracts, Playground → Visual Trace Explorer replay, Model Registry management, Experiment Lab comparison, Simulator charts, Shadow & Fallback dashboards |
| **Real-Browser End-to-End** | Playwright (`msedge`) | `frontend/e2e/routing_lifecycle.spec.ts` | Live headless browser flow operating against running FastAPI + SQLite + Vite servers |

---

## 2. Running the Tests

### Backend Tests & Coverage Report

```bash
cd backend
.venv/Scripts/python.exe -m pytest -v
.venv/Scripts/python.exe -m pytest --cov=app --cov-report=term-missing -v
```

### Frontend Unit Tests & Build Check

```bash
cd frontend
npm run build
npm test
```

### Real-Browser E2E Tests (Playwright)

Start the backend (`uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000` with `PROVIDER_MODE=mock`) and frontend (`vite --host 127.0.0.1 --port 5173`), then run:

```bash
cd frontend
npm run test:e2e
```

---

## 3. Hardening Coverage Matrix (Phase 9)

### Negative Validation Tests (`test_phase9_negative_and_security.py`)
- **Invalid Tiers:** `POST /api/v1/models`, `GET /api/v1/models?tier=...`, and `POST /api/v1/route` reject unknown tiers (`422`).
- **Disabled Models:** Disabling all eligible models causes `/route`, `/simulations/run`, and `/experiments` to fail safely with `503 Service Unavailable`.
- **Invalid Routing Strategies:** Unknown `router_strategy` or `strategy` values return `422`; direct `RouterRegistry().get(...)` raises `KeyError`.
- **Invalid Dataset & Experiment Versions:** Empty versions (`422`), duplicate version conflicts (`409`), malformed upload cases (`400`), and nonexistent IDs (`404`) are verified.
- **Missing Routing Configs & Shadow Routers:** Deleting active `routing_configs` switches `/ready` to `503` while allowing `/route` to fall back to `Settings` defaults cleanly; an invalid DB `shadow_router` logs `shadow_error` inside `routing_artifacts.debug_data` without failing the primary route.

### Security & Credential Redaction Tests
- Raw OpenAI-style keys (`sk-...`), bearer headers (`Bearer ...`), and inline secret assignments (`password=...`, `api_key=...`) are scrubbed prior to persisting `RoutingRequest.query`, `RoutingRequest.response_text`, `RoutingArtifact.classifier_output`, `RoutingArtifact.debug_data`, and `AuditLog` entries.
- `JsonFormatter` redacts nested credential keys (`api_key`, `authorization`, `password`) from structured logs.
- `OpenAICompatibleProvider` raises `ProviderError`, `ProviderRateLimitError`, and `ProviderTimeoutError` cleanly without logging or persisting credentials.

### Concurrency & Simulator Integrity Tests
- **10 & 50 Concurrent Requests:** Verified via `asyncio.gather` against isolated per-request `AsyncSession` instances backed by SQLite WAL + `busy_timeout`, producing `10/10` and `50/50` unique `request_id` values and exact aggregate counts.
- **Export / Reload / Deterministic Replay:** Dataset portable JSON export (`GET /api/v1/datasets/{id}/export`) reloaded into a new dataset version (`POST /api/v1/datasets/upload`) reproduces identical `tier_distribution`, `estimated_cost`, `estimated_savings`, `estimated_latency_ms`, `estimated_quality_impact`, and `trace_data` snapshots.

---

## 4. Measured Test & Coverage Results

| Check | Command | Result |
| --- | --- | --- |
| Backend Suite + Coverage | `pytest --cov=app --cov-report=term-missing -v` | **33 passed**, `0` failed (**95% total coverage**, `2735` statements / `145` missed) |
| Frontend Build | `npm run build` | Passed (`0` TypeScript errors) |
| Frontend Unit Tests | `npm test` | **7 passed**, `0` failed |
| Playwright E2E Suite | `npm run test:e2e` | **1 passed**, `0` failed |

### Key Module Coverage Highlights
- `app/api/v1/analytics.py`, `classification.py`, `health.py`, `routing.py`, `simulations.py`: **100%**
- `app/classification/classifier.py`, `features.py`: **100%**
- `app/core/security.py`: **100%**
- `app/engines/evaluation_engine.py`, `shadow_engine.py`: **100%**
- `app/routing/base.py`, `hybrid.py`, `registry.py`: **100%** (`rule_based.py`: **96%**, `scoring.py`: **98%**)
- `app/services/audit_service.py`, `classification_service.py`, `simulator_service.py`: **100%** (`routing_service.py`: **98%**, `analytics_service.py`: **95%**, `experiment_service.py`: **94%**)
