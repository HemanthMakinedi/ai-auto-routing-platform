import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient } from "../api/client";
import type {
  CostAnalyticsResponse,
  DatasetSummaryItem,
  ExperimentComparisonResponse,
  ExperimentItem,
  FallbackAnalyticsResponse,
  ModelRegistryItem,
  OverviewAnalyticsResponse,
  PerformanceAnalyticsResponse,
  ReadinessResponse,
  RoutingEvaluationItem,
  RoutingQualityAnalyticsResponse,
  RoutingRequestDetail,
  ShadowAnalyticsResponse,
  ShadowDecisionItem,
  SimulationRunItem,
} from "../types/api";

const MOCK_READINESS: ReadinessResponse = {
  status: "ready",
  database: "ok",
  routing_config_active: true,
  enabled_models_count: 3,
  tiers_available: ["small", "medium", "large"],
  tier_counts: { small: 1, medium: 1, large: 1 },
};

const MOCK_OVERVIEW: OverviewAnalyticsResponse = {
  total_requests: 12,
  completed_requests: 12,
  failed_requests: 0,
  routing_accuracy_percent: 83.3,
  acceptable_rate_percent: 16.7,
  incorrect_rate_percent: 0,
  overrouting_rate_percent: 8.3,
  underrouting_rate_percent: 0,
  avg_quality_score: 0.94,
  actual_cost: 0.0012,
  potential_cost: 0.0085,
  cost_savings: 0.0073,
  cost_lost: 0.0001,
  cost_efficiency_percent: 85.9,
  avg_latency_ms: 215.4,
  fallback_rate_percent: 8.3,
  requests_by_tier: { small: 6, medium: 4, large: 2 },
  requests_by_model: { "gpt-4o-mini-mock": 6, "claude-sonnet-mock": 4, "gpt-4o-mock": 2 },
  requests_by_strategy: { hybrid: 8, rule_based: 4 },
  daily_trends: [
    {
      date: "2026-12-13",
      requests: 12,
      actual_cost: 0.0012,
      potential_cost: 0.0085,
      cost_savings: 0.0073,
      avg_latency_ms: 215.4,
    },
  ],
};

const MOCK_ROUTE_DETAIL: RoutingRequestDetail = {
  id: 1,
  request_id: "req-abc-1234",
  query: "Translate hello to Spanish",
  complexity_score: 0.14,
  classification: "simple",
  confidence: 0.94,
  router_strategy: "hybrid",
  selected_tier: "small",
  selected_model: "gpt-4o-mini-mock",
  latency: 112.5,
  cost: 0.00002,
  cost_savings: 0.00068,
  fallback_used: false,
  status: "completed",
  created_at: "2026-12-13T10:00:00Z",
  feature_values: { features: { word_count: 4 }, contributions: { length: 0.08 } },
  classification_reason: "Short translation task with minimal reasoning cues.",
  input_tokens: 18,
  output_tokens: 24,
  cost_if_small: 0.00002,
  cost_if_medium: 0.0002,
  cost_if_large: 0.0007,
  cost_lost: 0,
  cost_efficiency: 97.1,
  response_text: "Hola",
  trace_steps: [{ stage: "classified", tier: "simple" }],
  decisions: [
    {
      id: 1,
      decision_id: "dec-1",
      router_name: "hybrid",
      selected_tier: "small",
      selected_model: "gpt-4o-mini-mock",
      decision_reason: "Simple query routed to low-cost small tier.",
      confidence: 0.94,
      created_at: "2026-12-13T10:00:00Z",
    },
  ],
  evaluations: [
    {
      id: 1,
      evaluation_id: "eval-1",
      request_id_str: "req-abc-1234",
      expected_tier: "small",
      selected_tier: "small",
      result: "correct",
      quality_score: 1.0,
      is_overrouting: false,
      is_underrouting: false,
      confidence_score: 0.94,
      explanation: "Exact tier match (small).",
      created_at: "2026-12-13T10:00:00Z",
    },
  ],
  shadow_decisions: [
    {
      id: 1,
      shadow_id: "shd-1",
      request_id_str: "req-abc-1234",
      actual_router: "hybrid",
      shadow_router: "rule_based",
      actual_decision: { tier: "small", model: "gpt-4o-mini-mock", reason: "Hybrid chose small" },
      shadow_decision: { tier: "medium", model: "claude-sonnet-mock", reason: "Rule escalated" },
      agreement: false,
      tier_difference: true,
      model_difference: true,
      cost_delta: 0.00018,
      latency_delta: 145.0,
      created_at: "2026-12-13T10:00:00Z",
    },
  ],
  fallback_events: [],
  artifacts: [
    {
      id: 1,
      artifact_id: "art-1",
      classifier_output: { classification: "simple", complexity_score: 0.14 },
      router_scores: { hybrid: 0.92 },
      candidate_models: [{ model_name: "gpt-4o-mini-mock", tier: "small" }],
      candidate_scores: { "gpt-4o-mini-mock": 0.93 },
      rejection_reasons: { "gpt-4o-mock": "Overprovisioned for simple tier" },
      debug_data: null,
      created_at: "2026-12-13T10:00:00Z",
    },
  ],
};

const MOCK_MODELS: ModelRegistryItem[] = [
  {
    id: 1,
    model_id: "mod-small-1",
    model_name: "gpt-4o-mini-mock",
    provider: "mock",
    tier: "small",
    status: "enabled",
    context_window: 32768,
    cost_per_million_tokens: 0.15,
    latency_class: "low",
    estimated_latency_ms: 120,
    description: "Fast economical small model",
    created_at: "2026-12-13T09:00:00Z",
    updated_at: "2026-12-13T09:00:00Z",
  },
  {
    id: 2,
    model_id: "mod-large-1",
    model_name: "gpt-4o-mock",
    provider: "mock",
    tier: "large",
    status: "enabled",
    context_window: 128000,
    cost_per_million_tokens: 10.0,
    latency_class: "high",
    estimated_latency_ms: 950,
    description: "Reasoning flagship model",
    created_at: "2026-12-13T09:00:00Z",
    updated_at: "2026-12-13T09:00:00Z",
  },
];

const MOCK_ROUTING_QUALITY: RoutingQualityAnalyticsResponse = {
  total_evaluations: 12,
  correct_count: 10,
  acceptable_count: 1,
  incorrect_count: 1,
  routing_accuracy_percent: 83.3,
  acceptable_routing_rate_percent: 8.3,
  incorrect_routing_rate_percent: 8.3,
  overrouting_count: 1,
  overrouting_rate_percent: 8.3,
  underrouting_count: 1,
  underrouting_rate_percent: 8.3,
  avg_quality_score: 0.91,
  tier_matrix: { small: { small: 5, medium: 1, large: 0 } },
};

const MOCK_COST_ANALYTICS: CostAnalyticsResponse = {
  total_requests: 12,
  actual_cost: 0.0012,
  potential_cost: 0.0085,
  cost_savings: 0.0073,
  cost_lost: 0.0001,
  cost_efficiency_percent: 85.9,
  cost_if_small_total: 0.0006,
  cost_if_medium_total: 0.0031,
  cost_if_large_total: 0.0085,
  cost_per_tier: { small: 0.0002, medium: 0.0005, large: 0.0005 },
  savings_by_tier: { small: 0.0052, medium: 0.0021 },
  savings_by_strategy: { hybrid: 0.005, rule_based: 0.0023 },
  savings_by_model: { "gpt-4o-mini-mock": 0.0052 },
  cost_trends: MOCK_OVERVIEW.daily_trends,
};

const MOCK_PERF_ANALYTICS: PerformanceAnalyticsResponse = {
  total_requests: 12,
  average_latency_ms: 215.4,
  min_latency_ms: 95,
  max_latency_ms: 980,
  p50_latency_ms: 140,
  p95_latency_ms: 820,
  p99_latency_ms: 960,
  fallback_rate_percent: 8.3,
  timeout_rate_percent: 4.1,
  provider_error_rate_percent: 4.2,
  latency_by_tier: { small: 120, medium: 320, large: 950 },
  latency_by_model: { "gpt-4o-mini-mock": 120 },
};

const MOCK_EVALS: RoutingEvaluationItem[] = MOCK_ROUTE_DETAIL.evaluations;

const MOCK_DATASETS: DatasetSummaryItem[] = [
  {
    id: 1,
    dataset_id: "ds-default-1",
    dataset_name: "core-routing-benchmark",
    dataset_version: "v1.0",
    description: "Core benchmark queries",
    item_count: 18,
    created_at: "2026-12-13T09:00:00Z",
    updated_at: "2026-12-13T09:00:00Z",
  },
];

const MOCK_EXPERIMENTS: ExperimentItem[] = [
  {
    id: 1,
    experiment_id: "exp-rule-1",
    experiment_name: "RuleBased Baseline",
    strategy: "rule_based",
    version: "v1.0",
    description: null,
    config_payload: null,
    created_at: "2026-12-13T09:10:00Z",
    results: [
      {
        id: 1,
        result_id: "res-1",
        total_items: 18,
        accuracy: 0.78,
        acceptable_rate: 0.89,
        overrouting_rate: 0.11,
        underrouting_rate: 0.05,
        avg_quality_score: 0.85,
        total_cost: 0.0021,
        cost_savings: 0.0059,
        avg_latency_ms: 240.0,
        latency_savings: 610.0,
        fallback_rate: 0.05,
        created_at: "2026-12-13T09:10:00Z",
      },
    ],
  },
  {
    id: 2,
    experiment_id: "exp-hybrid-1",
    experiment_name: "Hybrid Candidate",
    strategy: "hybrid",
    version: "v1.1",
    description: null,
    config_payload: null,
    created_at: "2026-12-13T09:15:00Z",
    results: [
      {
        id: 2,
        result_id: "res-2",
        total_items: 18,
        accuracy: 0.94,
        acceptable_rate: 1.0,
        overrouting_rate: 0.06,
        underrouting_rate: 0.0,
        avg_quality_score: 0.95,
        total_cost: 0.0014,
        cost_savings: 0.0066,
        avg_latency_ms: 195.0,
        latency_savings: 655.0,
        fallback_rate: 0.02,
        created_at: "2026-12-13T09:15:00Z",
      },
    ],
  },
];

const MOCK_EXPERIMENT_COMPARISON: ExperimentComparisonResponse = {
  experiment_a: MOCK_EXPERIMENTS[0],
  experiment_b: MOCK_EXPERIMENTS[1],
  accuracy_delta: 0.16,
  cost_delta: -0.0007,
  cost_savings_delta: 0.0007,
  latency_delta: -45.0,
  latency_savings_delta: 45.0,
  quality_delta: 0.1,
  fallback_delta: -0.03,
  winner: "Hybrid Candidate (hybrid)",
};

const MOCK_SIMULATION: SimulationRunItem = {
  id: 1,
  simulation_id: "sim-100-1",
  strategy: "hybrid",
  request_count: 100,
  tier_distribution: { small: 55, medium: 30, large: 15 },
  estimated_cost: 0.012,
  baseline_large_cost: 0.075,
  baseline_model_name: "always_large_model",
  estimated_savings: 0.063,
  estimated_latency_ms: 210.5,
  baseline_large_latency_ms: 950.0,
  estimated_latency_savings_ms: 739.5,
  estimated_quality_impact: 0.96,
  estimated_fallback_rate: 4.0,
  summary_payload: { savings_pct: 84.0 },
  trace_data: {
    classification_outputs: [{ tier: "simple", score: 0.15 }],
    routing_decisions: [{ selected_tier: "small", model: "gpt-4o-mini-mock" }],
    candidate_scores: [{ "gpt-4o-mini-mock": 0.94 }],
  },
  created_at: "2026-12-13T09:20:00Z",
};

const MOCK_SHADOW_ANALYTICS: ShadowAnalyticsResponse = {
  total_comparisons: 6,
  exact_agreements: 4,
  disagreements: 2,
  agreement_rate_percent: 66.7,
  disagreement_rate_percent: 33.3,
  tier_difference_count: 2,
  tier_difference_rate_percent: 33.3,
  model_difference_count: 2,
  model_difference_rate_percent: 33.3,
  avg_cost_delta: 0.00018,
  avg_latency_delta_ms: 145.0,
};

const MOCK_SHADOW_DECISIONS: ShadowDecisionItem[] = MOCK_ROUTE_DETAIL.shadow_decisions;

const MOCK_FALLBACK_ANALYTICS: FallbackAnalyticsResponse = {
  total_events: 2,
  recovered_count: 1,
  partially_recovered_count: 1,
  failed_count: 0,
  recovery_success_rate_percent: 100.0,
  avg_recovery_latency_ms: 185.0,
  by_trigger: { timeout: 1, rate_limit: 1 },
  by_action: { retry: 1, escalate_tier: 1 },
  events: [
    {
      id: 1,
      event_id: "fb-1",
      request_id_str: "req-abc-1234",
      trigger_type: "timeout",
      action_taken: "escalate_tier",
      outcome: "recovered",
      reason: "Simulated primary timeout escalated to medium tier",
      original_model: "gpt-4o-mini-mock",
      fallback_model: "claude-sonnet-mock",
      recovery_success: true,
      recovery_latency: 185.0,
      created_at: "2026-12-13T09:30:00Z",
    },
  ],
};

function setupDefaultMocks() {
  vi.spyOn(apiClient, "getReadiness").mockResolvedValue(MOCK_READINESS);
  vi.spyOn(apiClient, "getOverviewAnalytics").mockResolvedValue(MOCK_OVERVIEW);
  vi.spyOn(apiClient, "routeQuery").mockResolvedValue(MOCK_ROUTE_DETAIL);
  vi.spyOn(apiClient, "listRoutes").mockResolvedValue({
    items: [MOCK_ROUTE_DETAIL],
    total: 1,
    page: 1,
    page_size: 40,
    total_pages: 1,
  });
  vi.spyOn(apiClient, "getRouteDetail").mockResolvedValue(MOCK_ROUTE_DETAIL);
  vi.spyOn(apiClient, "getRoutingAnalytics").mockResolvedValue(MOCK_ROUTING_QUALITY);
  vi.spyOn(apiClient, "getCostAnalytics").mockResolvedValue(MOCK_COST_ANALYTICS);
  vi.spyOn(apiClient, "getPerformanceAnalytics").mockResolvedValue(MOCK_PERF_ANALYTICS);
  vi.spyOn(apiClient, "listEvaluations").mockResolvedValue({
    items: MOCK_EVALS,
    total: 1,
    page: 1,
    page_size: 20,
    total_pages: 1,
  });
  vi.spyOn(apiClient, "listModels").mockResolvedValue({
    items: MOCK_MODELS,
    total: 2,
    page: 1,
    page_size: 20,
    total_pages: 1,
  });
  vi.spyOn(apiClient, "createModel").mockResolvedValue({
    ...MOCK_MODELS[0],
    model_id: "mod-new-1",
    model_name: "fast-nano-v1",
  });
  vi.spyOn(apiClient, "updateModel").mockResolvedValue({
    ...MOCK_MODELS[0],
    cost_per_million_tokens: 0.25,
  });
  vi.spyOn(apiClient, "disableModel").mockResolvedValue({
    ...MOCK_MODELS[0],
    status: "disabled",
  });
  vi.spyOn(apiClient, "enableModel").mockResolvedValue({
    ...MOCK_MODELS[0],
    status: "enabled",
  });
  vi.spyOn(apiClient, "listDatasets").mockResolvedValue(MOCK_DATASETS);
  vi.spyOn(apiClient, "listExperiments").mockResolvedValue(MOCK_EXPERIMENTS);
  vi.spyOn(apiClient, "runExperiment").mockResolvedValue(MOCK_EXPERIMENTS[1]);
  vi.spyOn(apiClient, "compareExperiments").mockResolvedValue(MOCK_EXPERIMENT_COMPARISON);
  vi.spyOn(apiClient, "listSimulations").mockResolvedValue([MOCK_SIMULATION]);
  vi.spyOn(apiClient, "runSimulation").mockResolvedValue({
    ...MOCK_SIMULATION,
    simulation_id: "sim-500-2",
    request_count: 500,
  });
  vi.spyOn(apiClient, "getShadowAnalytics").mockResolvedValue(MOCK_SHADOW_ANALYTICS);
  vi.spyOn(apiClient, "listShadowDecisions").mockResolvedValue({
    items: MOCK_SHADOW_DECISIONS,
    total: 1,
    page: 1,
    page_size: 25,
    total_pages: 1,
  });
  vi.spyOn(apiClient, "getFallbackAnalytics").mockResolvedValue(MOCK_FALLBACK_ANALYTICS);
}

describe("AI Auto-Routing Frontend Application", () => {
  beforeEach(() => {
    setupDefaultMocks();
  });

  it("renders Overview Dashboard from live analytics API", async () => {
    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("Overview Dashboard", { selector: "h1,h2" })).toBeInTheDocument();
    });
    expect(await screen.findAllByText("83.3%")).not.toHaveLength(0);
    expect(await screen.findByText("ready")).toBeInTheDocument();
  });

  it("routes a query in Playground and opens the 7-stage Visual Trace Explorer timeline", async () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Routing Playground" }));
    fireEvent.click(await screen.findByRole("button", { name: /Route Query/i }));

    await waitFor(() => {
      expect(apiClient.routeQuery).toHaveBeenCalled();
    });
    expect(await screen.findByText("req-abc-1234")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Open Visual Trace Timeline/i }));

    expect(await screen.findByText("1. Query")).toBeInTheDocument();
    expect(await screen.findByText("2. Features")).toBeInTheDocument();
    expect(await screen.findByText("3. Complexity Classification")).toBeInTheDocument();
    expect(await screen.findByText("4. Router Scoring")).toBeInTheDocument();
    expect(await screen.findByText("5. Selected Tier")).toBeInTheDocument();
    expect(await screen.findByText("6. Fallback")).toBeInTheDocument();
    expect(await screen.findByText("7. Result")).toBeInTheDocument();
  });

  it("displays Routing Analytics with Correct, Acceptable, Incorrect, Overrouting, and Underrouting", async () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Routing Analytics" }));

    expect(
      await screen.findByText(/Routing Evaluation & Cost Analytics/i)
    ).toBeInTheDocument();
    expect(await screen.findAllByText(/Overrouting/i)).not.toHaveLength(0);
    expect(await screen.findAllByText(/Underrouting/i)).not.toHaveLength(0);
    expect(await screen.findByText("Exact tier match (small).")).toBeInTheDocument();
  });

  it("manages models in Model Registry (create, edit, disable)", async () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Model Registry" }));

    expect(await screen.findByText("gpt-4o-mini-mock")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /\+ Register Model/i }));
    fireEvent.change(screen.getByLabelText("Model Name"), {
      target: { value: "fast-nano-v1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Model" }));

    await waitFor(() => {
      expect(apiClient.createModel).toHaveBeenCalledWith(
        expect.objectContaining({ model_name: "fast-nano-v1" })
      );
    });

    const editButtons = screen.getAllByRole("button", { name: "Edit" });
    fireEvent.click(editButtons[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Update Model" }));
    await waitFor(() => {
      expect(apiClient.updateModel).toHaveBeenCalled();
    });

    const disableButtons = screen.getAllByRole("button", { name: "Disable" });
    fireEvent.click(disableButtons[0]);
    await waitFor(() => {
      expect(apiClient.disableModel).toHaveBeenCalledWith("mod-small-1");
    });
  });

  it("runs and compares RuleBased vs Hybrid strategies in Experiment Lab", async () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Experiment Lab" }));

    expect(await screen.findByText("RuleBased Baseline")).toBeInTheDocument();
    expect(await screen.findByText("Hybrid Candidate")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    await waitFor(() => {
      expect(apiClient.compareExperiments).toHaveBeenCalledWith("exp-rule-1", "exp-hybrid-1");
    });
    expect(await screen.findByText("Accuracy Delta")).toBeInTheDocument();
  });

  it("executes offline simulations and shows always_large_model baseline savings", async () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Simulator Dashboard" }));

    expect(await screen.findByText("Offline Routing Simulator")).toBeInTheDocument();
    expect(await screen.findAllByText(/always_large_model/i)).not.toHaveLength(0);
    expect(await screen.findByText("4.0%")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Request Volume"), { target: { value: "500" } });
    fireEvent.click(screen.getByRole("button", { name: /Run Offline Simulation/i }));
    await waitFor(() => {
      expect(apiClient.runSimulation).toHaveBeenCalledWith(
        expect.objectContaining({ request_count: 500 })
      );
    });
  });

  it("renders Shadow Routing side-by-side comparison and Fallback Recovery events", async () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Shadow Routing" }));

    expect(await screen.findByText("Shadow Routing Comparison")).toBeInTheDocument();
    expect(await screen.findByText("Actual Route (hybrid)")).toBeInTheDocument();
    expect(await screen.findByText("Shadow Route (rule_based)")).toBeInTheDocument();
    expect(await screen.findByText("gpt-4o-mini-mock")).toBeInTheDocument();
    expect(await screen.findByText("claude-sonnet-mock")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Fallback Analytics" }));
    expect(await screen.findByText(/Fallback & Recovery Analytics/i)).toBeInTheDocument();
    expect(
      await screen.findByText("Simulated primary timeout escalated to medium tier")
    ).toBeInTheDocument();
  });
});
