# Deployment & Operations Guide — AI Auto-Routing Platform

This guide covers local development setup (SQLite + Vite proxy) and containerized production deployment (PostgreSQL + FastAPI + Nginx via Docker Compose).

---

## 1. Environment Variables (`.env.example`)

Copy [`.env.example`](../.env.example) to `.env` before running locally:

| Variable | Default | Description |
| --- | --- | --- |
| `APP_NAME` | `AI Auto-Routing Platform` | Service name displayed in OpenAPI & `/health` |
| `APP_ENV` | `development` | Environment label (`development`, `test`, `production`) |
| `APP_DEBUG` | `false` | Enables FastAPI debug mode when `true` |
| `LOG_LEVEL` | `INFO` | Root JSON logger verbosity (`JsonFormatter`) |
| `API_HOST` | `0.0.0.0` | Uvicorn bind host |
| `API_PORT` | `8000` | Uvicorn bind port |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| `DATABASE_URL` | `sqlite+aiosqlite:///./auto_routing.db` | Async SQLAlchemy URL (`postgresql+psycopg://...` in Compose/Prod) |
| `PROVIDER_MODE` | `mock` | `mock` for deterministic zero-credit execution or `live` for OpenAI-compatible HTTP endpoints |
| `DEFAULT_ROUTER` | `hybrid` | Active default strategy (`rule_based`, `scoring`, `hybrid`) |
| `SHADOW_ROUTER` | `rule_based` | Default observational shadow strategy |
| `COST_WEIGHT` | `0.35` | Scoring router cost weight (`0.0–1.0`) |
| `LATENCY_WEIGHT` | `0.25` | Scoring router latency weight (`0.0–1.0`) |
| `QUALITY_WEIGHT` | `0.40` | Scoring router tier-quality fit weight (`0.0–1.0`) |
| `CONFIDENCE_THRESHOLD` | `0.65` | Rule/Hybrid low-confidence escalation cutoff |
| `ROUTING_TIMEOUT_SECONDS` | `15.0` | Per-provider request execution timeout |
| `ROUTING_MAX_RETRIES` | `2` | Maximum fallback retry attempts |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Optional upstream OpenAI-compatible endpoint |
| `LLM_API_KEY` | *(empty)* | Optional live provider API key (never persisted or logged) |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Frontend build-time API origin (empty string behind Nginx reverse proxy) |

---

## 2. Local Development

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Vite serves the dashboard at `http://localhost:5173` and proxies `/api`, `/health`, and `/ready` to `http://127.0.0.1:8000`.

---

## 3. Production Docker Compose Stack

The [docker-compose.yml](../docker-compose.yml) stack provisions:
- `postgres` (`postgres:16-alpine` with `pg_isready` healthcheck and persistent volume)
- `backend` ([backend.Dockerfile](../docker/backend.Dockerfile) running non-root, executing `alembic upgrade head`, then `uvicorn`)
- `frontend` ([frontend.Dockerfile](../docker/frontend.Dockerfile) building Vite static bundle and serving via Nginx + [nginx.conf](../docker/nginx.conf))

```bash
cp .env.example .env
docker compose up --build -d
```

- Frontend Dashboard: `http://localhost:5173`
- Backend API & Swagger Docs: `http://localhost:8000/docs`

---

## 4. Health & Readiness Checks

| Probe | Path | Behavior |
| --- | --- | --- |
| **Liveness** | `GET /health` | Returns `200 OK` (`{"status": "ok", ...}`) when FastAPI is serving |
| **Readiness** | `GET /ready` | Verifies SQL database connectivity (`SELECT 1`), at least one active `routing_configs` row, and at least one enabled model tier; returns `503` if unready |
