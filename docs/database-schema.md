# Database Schema & ERD — AI Auto-Routing Platform

The persistence layer uses SQLAlchemy 2.0 Async ORM + Alembic migrations across **15 normalized tables**, supporting SQLite (`sqlite+aiosqlite`) in development and PostgreSQL (`postgresql+psycopg`) in production.

---

## Entity-Relationship Diagram

```mermaid
erDiagram
    models_registry ||--o{ routing_requests : "selected_model_id"
    routing_requests ||--o{ routing_decisions : "request_id"
    routing_requests ||--o{ routing_evaluations : "request_id"
    routing_requests ||--o{ shadow_decisions : "request_id"
    routing_requests ||--o{ fallback_events : "request_id"
    routing_requests ||--o{ routing_artifacts : "request_id"

    routing_benchmark_datasets ||--o{ routing_benchmark_items : "dataset_id"
    routing_benchmark_datasets ||--o{ experiment_results : "dataset_id"
    routing_experiments ||--o{ experiment_results : "experiment_id"

    models_registry {
        int id PK
        string model_id UK
        string model_name UK
        string provider
        string tier
        string status
        int context_window
        float cost_per_million_tokens
        string latency_class
        float estimated_latency_ms
    }

    routing_configs {
        int id PK
        string config_id UK
        string config_key UK
        string default_router
        string shadow_router
        float cost_weight
        float latency_weight
        float quality_weight
        float confidence_threshold
        bool is_active
    }

    routing_requests {
        int id PK
        string request_id UK
        text query
        json feature_values
        float complexity_score
        string classification
        float confidence
        string router_strategy
        string selected_tier
        int selected_model_id FK
        string selected_model
        float latency
        float cost
        float cost_if_small
        float cost_if_medium
        float cost_if_large
        float cost_savings
        float cost_lost
        float cost_efficiency
        bool fallback_used
        string status
    }

    routing_decisions {
        int id PK
        string decision_id UK
        int request_id FK
        string router_name
        string selected_tier
        string selected_model
        float confidence
    }

    routing_evaluations {
        int id PK
        string evaluation_id UK
        int request_id FK
        string expected_tier
        string selected_tier
        string result
        float quality_score
        bool is_overrouting
        bool is_underrouting
    }

    shadow_decisions {
        int id PK
        string shadow_id UK
        int request_id FK
        string actual_router
        string shadow_router
        json actual_decision
        json shadow_decision
        bool agreement
        bool tier_difference
        bool model_difference
        float cost_delta
        float latency_delta
    }

    fallback_events {
        int id PK
        string event_id UK
        int request_id FK
        string trigger_type
        string action_taken
        string outcome
        string original_model
        string fallback_model
        bool recovery_success
        float recovery_latency
    }

    routing_artifacts {
        int id PK
        string artifact_id UK
        int request_id FK
        json classifier_output
        json router_scores
        json candidate_models
        json candidate_scores
        json rejection_reasons
        json debug_data
    }

    routing_benchmark_datasets {
        int id PK
        string dataset_id UK
        string dataset_name
        string dataset_version
    }

    routing_benchmark_items {
        int id PK
        string item_id UK
        int dataset_id FK
        text query
        string expected_tier
        string expected_complexity
    }

    routing_experiments {
        int id PK
        string experiment_id UK
        string experiment_name
        string strategy
        string version
    }

    experiment_results {
        int id PK
        string result_id UK
        int experiment_id FK
        int dataset_id FK
        int total_items
        float accuracy
        float cost_savings
        float latency_savings
        float fallback_rate
    }

    simulation_runs {
        int id PK
        string simulation_id UK
        string strategy
        int request_count
        json tier_distribution
        float estimated_cost
        float baseline_large_cost
        float estimated_savings
        json trace_data
    }

    analytics_snapshots {
        int id PK
        string snapshot_id UK
        string snapshot_type
        string scope_key
        json payload
    }

    audit_logs {
        int id PK
        string audit_id UK
        string entity
        string entity_id
        string change_type
        string actor
        json previous_value
        json new_value
    }
```

---

## Table Summary & Migrations

| Table | Purpose | Alembic Revision Chain |
| --- | --- | --- |
| `models_registry`, `routing_configs` | Active model catalog and dynamic weight/threshold policies | `64a8c5d3e934` (`initial_routing_schema`) |
| `routing_requests`, `routing_decisions`, `routing_artifacts` | Full request lifecycle, decision explanation, candidate scores, and feature/classifier snapshots | `64a8c5d3e934` → `76106f4d91cf` → `4021ccab0c1c` |
| `routing_evaluations`, `analytics_snapshots` | Routing quality (`correct` / `acceptable` / `incorrect`, `quality_score`) and pre-aggregated snapshots | `32a89c694460` |
| `shadow_decisions`, `fallback_events`, `simulation_runs` | Side-by-side shadow divergence deltas, fallback recovery outcomes, and offline baseline simulations | `88364e762a9d` |
| `routing_benchmark_datasets`, `routing_benchmark_items`, `routing_experiments`, `experiment_results`, `audit_logs` | Versioned datasets, multi-strategy experiments, and immutable administrative audit trail | `64a8c5d3e934` → `88364e762a9d` |
