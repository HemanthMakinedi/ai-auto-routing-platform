export type ModelTier = "small" | "medium" | "large";
export type ModelStatus = "enabled" | "disabled";
export type LatencyClass = "low" | "medium" | "high";
export type ComplexityTier = "simple" | "medium" | "complex";
export type RouterStrategy = "rule_based" | "scoring" | "hybrid";
export type RoutingStatus =
  | "created"
  | "classified"
  | "routed"
  | "executed"
  | "failed"
  | "fallback_triggered"
  | "completed";
export type RoutingEvaluationResult = "correct" | "acceptable" | "incorrect";
export type FallbackTrigger = "timeout" | "rate_limit" | "provider_error";
export type FallbackAction = "retry" | "escalate_tier" | "alternative_model";
export type FallbackOutcome = "recovered" | "partially_recovered" | "failed";
export type FaultSimulationType =
  | "timeout"
  | "rate_limit"
  | "provider_error"
  | "slow_response";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
}

export interface ReadinessResponse {
  status: string;
  database: string;
  routing_config_active: boolean;
  enabled_models_count: number;
  tiers_available: string[];
  tier_counts: Record<string, number>;
  reason?: string | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ModelRegistryItem {
  id: number;
  model_id: string;
  model_name: string;
  provider: string;
  tier: ModelTier;
  status: ModelStatus;
  context_window: number;
  cost_per_million_tokens: number;
  latency_class: LatencyClass;
  estimated_latency_ms: number;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface ModelCreatePayload {
  model_name: string;
  provider: string;
  tier: ModelTier;
  status?: ModelStatus;
  context_window: number;
  cost_per_million_tokens: number;
  latency_class: LatencyClass;
  estimated_latency_ms: number;
  description?: string;
}

export interface ModelUpdatePayload {
  tier?: ModelTier;
  status?: ModelStatus;
  context_window?: number;
  cost_per_million_tokens?: number;
  latency_class?: LatencyClass;
  estimated_latency_ms?: number;
  description?: string;
}

export interface RoutingDecisionRecord {
  id: number;
  decision_id: string;
  router_name: string;
  selected_tier: string;
  selected_model: string;
  decision_reason: string;
  confidence: number;
  created_at: string;
}

export interface RoutingEvaluationItem {
  id: number;
  evaluation_id: string;
  request_id_str: string | null;
  expected_tier: ModelTier;
  selected_tier: ModelTier;
  result: RoutingEvaluationResult;
  quality_score: number;
  is_overrouting: boolean;
  is_underrouting: boolean;
  confidence_score: number;
  explanation: string;
  created_at: string;
}

export interface ShadowDecisionItem {
  id: number;
  shadow_id: string;
  request_id_str: string | null;
  actual_router: string;
  shadow_router: string;
  actual_decision: Record<string, unknown>;
  shadow_decision: Record<string, unknown>;
  agreement: boolean;
  tier_difference: boolean;
  model_difference: boolean;
  cost_delta: number;
  latency_delta: number;
  created_at: string;
}

export interface FallbackEventItem {
  id: number;
  event_id: string;
  request_id_str: string | null;
  trigger_type: FallbackTrigger;
  action_taken: FallbackAction;
  outcome: FallbackOutcome;
  reason: string;
  original_model: string;
  fallback_model: string;
  recovery_success: boolean;
  recovery_latency: number;
  created_at: string;
}

export interface RoutingArtifactItem {
  id: number;
  artifact_id: string;
  classifier_output: Record<string, unknown>;
  router_scores: Record<string, number>;
  candidate_models: Array<Record<string, unknown>>;
  candidate_scores: Record<string, number> | null;
  rejection_reasons: Record<string, string> | null;
  debug_data: Record<string, unknown> | null;
  created_at: string;
}

export interface RoutingRequestSummary {
  id: number;
  request_id: string;
  query: string;
  complexity_score: number;
  classification: ComplexityTier;
  confidence: number;
  router_strategy: RouterStrategy;
  selected_tier: ModelTier;
  selected_model: string;
  latency: number;
  cost: number;
  cost_savings: number;
  fallback_used: boolean;
  status: RoutingStatus;
  created_at: string;
}

export interface RoutingRequestDetail extends RoutingRequestSummary {
  feature_values: Record<string, unknown> | null;
  classification_reason: string;
  input_tokens: number;
  output_tokens: number;
  cost_if_small: number;
  cost_if_medium: number;
  cost_if_large: number;
  cost_lost: number;
  cost_efficiency: number;
  response_text: string | null;
  trace_steps: Array<Record<string, unknown>> | null;
  decisions: RoutingDecisionRecord[];
  evaluations: RoutingEvaluationItem[];
  shadow_decisions: ShadowDecisionItem[];
  fallback_events: FallbackEventItem[];
  artifacts: RoutingArtifactItem[];
}

export interface RouteQueryPayload {
  query: string;
  router_strategy?: RouterStrategy;
  cost_weight?: number;
  latency_weight?: number;
  quality_weight?: number;
  expected_tier?: ModelTier;
  shadow_router?: RouterStrategy;
  enable_shadow?: boolean;
  enable_fallback?: boolean;
  simulate_fault?: FaultSimulationType;
}

export interface DailyTrendPoint {
  date: string;
  requests: number;
  actual_cost: number;
  potential_cost: number;
  cost_savings: number;
  avg_latency_ms: number;
}

export interface OverviewAnalyticsResponse {
  total_requests: number;
  completed_requests: number;
  failed_requests: number;
  routing_accuracy_percent: number;
  acceptable_rate_percent: number;
  incorrect_rate_percent: number;
  overrouting_rate_percent: number;
  underrouting_rate_percent: number;
  avg_quality_score: number | null;
  actual_cost: number;
  potential_cost: number;
  cost_savings: number;
  cost_lost: number;
  cost_efficiency_percent: number;
  avg_latency_ms: number;
  fallback_rate_percent: number;
  requests_by_tier: Record<string, number>;
  requests_by_model: Record<string, number>;
  requests_by_strategy: Record<string, number>;
  daily_trends: DailyTrendPoint[];
}

export interface CostAnalyticsResponse {
  total_requests: number;
  actual_cost: number;
  potential_cost: number;
  cost_savings: number;
  cost_lost: number;
  cost_efficiency_percent: number;
  cost_if_small_total: number;
  cost_if_medium_total: number;
  cost_if_large_total: number;
  cost_per_tier: Record<string, number>;
  savings_by_tier: Record<string, number>;
  savings_by_strategy: Record<string, number>;
  savings_by_model: Record<string, number>;
  cost_trends: DailyTrendPoint[];
}

export interface PerformanceAnalyticsResponse {
  total_requests: number;
  average_latency_ms: number;
  min_latency_ms: number;
  max_latency_ms: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  p99_latency_ms: number;
  fallback_rate_percent: number;
  timeout_rate_percent: number;
  provider_error_rate_percent: number;
  latency_by_tier: Record<string, number>;
  latency_by_model: Record<string, number>;
}

export interface RoutingQualityAnalyticsResponse {
  total_evaluations: number;
  correct_count: number;
  acceptable_count: number;
  incorrect_count: number;
  routing_accuracy_percent: number;
  acceptable_routing_rate_percent: number;
  incorrect_routing_rate_percent: number;
  overrouting_count: number;
  overrouting_rate_percent: number;
  underrouting_count: number;
  underrouting_rate_percent: number;
  avg_quality_score: number | null;
  tier_matrix: Record<string, Record<string, number>>;
}

export interface ShadowAnalyticsResponse {
  total_comparisons: number;
  exact_agreements: number;
  disagreements: number;
  agreement_rate_percent: number;
  disagreement_rate_percent: number;
  tier_difference_count: number;
  tier_difference_rate_percent: number;
  model_difference_count: number;
  model_difference_rate_percent: number;
  avg_cost_delta: number;
  avg_latency_delta_ms: number;
}

export interface FallbackAnalyticsResponse {
  total_events: number;
  recovered_count: number;
  partially_recovered_count: number;
  failed_count: number;
  recovery_success_rate_percent: number;
  avg_recovery_latency_ms: number;
  by_trigger: Record<string, number>;
  by_action: Record<string, number>;
  events: FallbackEventItem[];
}

export interface DatasetSummaryItem {
  id: number;
  dataset_id: string;
  dataset_name: string;
  dataset_version: string;
  description: string | null;
  item_count: number;
  created_at: string;
  updated_at: string;
}

export interface SimulationRunPayload {
  strategy: RouterStrategy;
  request_count: number;
  dataset_id?: string;
  simulated_fault_rate?: number;
}

export interface SimulationRunItem {
  id: number;
  simulation_id: string;
  strategy: string;
  request_count: number;
  tier_distribution: Record<string, number>;
  estimated_cost: number;
  baseline_large_cost: number;
  baseline_model_name: string;
  estimated_savings: number;
  estimated_latency_ms: number;
  baseline_large_latency_ms: number;
  estimated_latency_savings_ms: number;
  estimated_quality_impact: number;
  estimated_fallback_rate: number;
  summary_payload: Record<string, unknown> | null;
  trace_data: {
    classification_outputs?: Array<Record<string, unknown>>;
    routing_decisions?: Array<Record<string, unknown>>;
    candidate_scores?: Array<Record<string, number>>;
    traces?: Array<Record<string, unknown>>;
  } | null;
  created_at: string;
}

export interface ExperimentResultItem {
  id: number;
  result_id: string;
  total_items: number;
  accuracy: number;
  acceptable_rate: number;
  overrouting_rate: number;
  underrouting_rate: number;
  avg_quality_score: number;
  total_cost: number;
  cost_savings: number;
  avg_latency_ms: number;
  latency_savings: number;
  fallback_rate: number;
  created_at: string;
}

export interface ExperimentCreatePayload {
  experiment_name: string;
  strategy: RouterStrategy;
  version: string;
  description?: string;
  dataset_id?: string;
  simulated_fault_rate?: number;
}

export interface ExperimentItem {
  id: number;
  experiment_id: string;
  experiment_name: string;
  strategy: string;
  version: string;
  description: string | null;
  config_payload: Record<string, unknown> | null;
  created_at: string;
  results: ExperimentResultItem[];
}

export interface ExperimentComparisonResponse {
  experiment_a: ExperimentItem;
  experiment_b: ExperimentItem;
  accuracy_delta: number;
  cost_delta: number;
  cost_savings_delta: number;
  latency_delta: number;
  latency_savings_delta: number;
  quality_delta: number;
  fallback_delta: number;
  winner: string;
}
