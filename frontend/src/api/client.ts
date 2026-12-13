import type {
  CostAnalyticsResponse,
  DatasetSummaryItem,
  ExperimentComparisonResponse,
  ExperimentCreatePayload,
  ExperimentItem,
  FallbackAnalyticsResponse,
  HealthResponse,
  ModelCreatePayload,
  ModelRegistryItem,
  ModelUpdatePayload,
  OverviewAnalyticsResponse,
  PaginatedResponse,
  PerformanceAnalyticsResponse,
  ReadinessResponse,
  RouteQueryPayload,
  RoutingEvaluationItem,
  RoutingQualityAnalyticsResponse,
  RoutingRequestDetail,
  RoutingRequestSummary,
  ShadowAnalyticsResponse,
  ShadowDecisionItem,
  SimulationRunItem,
  SimulationRunPayload,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== "") {
      qs.set(key, String(val));
    }
  });
  const encoded = qs.toString();
  return encoded ? `?${encoded}` : "";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: string };
      if (data?.detail) {
        detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      detail = res.statusText || detail;
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const apiClient = {
  getHealth: () => request<HealthResponse>("/health"),
  getReadiness: () => request<ReadinessResponse>("/ready"),

  // Model Registry
  listModels: (params?: { tier?: string; status?: string; provider?: string }) =>
    request<PaginatedResponse<ModelRegistryItem>>(
      `/api/v1/models${buildQuery({
        tier: params?.tier,
        status: params?.status,
        provider: params?.provider,
        page_size: 100,
      })}`
    ),
  createModel: (payload: ModelCreatePayload) =>
    request<ModelRegistryItem>("/api/v1/models", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateModel: (modelId: string, payload: ModelUpdatePayload) =>
    request<ModelRegistryItem>(`/api/v1/models/${modelId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  enableModel: (modelId: string) =>
    request<ModelRegistryItem>(`/api/v1/models/${modelId}/enable`, { method: "POST" }),
  disableModel: (modelId: string) =>
    request<ModelRegistryItem>(`/api/v1/models/${modelId}/disable`, { method: "POST" }),

  // Routing & Trace Inspection
  routeQuery: (payload: RouteQueryPayload) =>
    request<RoutingRequestDetail>("/api/v1/route", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listRoutes: (params?: {
    router_strategy?: string;
    selected_tier?: string;
    status?: string;
    page?: number;
    page_size?: number;
  }) =>
    request<PaginatedResponse<RoutingRequestSummary>>(
      `/api/v1/route${buildQuery({
        router_strategy: params?.router_strategy,
        selected_tier: params?.selected_tier,
        status: params?.status,
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 30,
      })}`
    ),
  getRouteDetail: (requestId: string) =>
    request<RoutingRequestDetail>(`/api/v1/route/${requestId}`),

  // Evaluations
  listEvaluations: (params?: {
    request_id?: string;
    result?: string;
    is_overrouting?: boolean;
    is_underrouting?: boolean;
    page?: number;
    page_size?: number;
  }) =>
    request<PaginatedResponse<RoutingEvaluationItem>>(
      `/api/v1/evaluations${buildQuery({
        request_id: params?.request_id,
        result: params?.result,
        is_overrouting: params?.is_overrouting,
        is_underrouting: params?.is_underrouting,
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 50,
      })}`
    ),

  // Analytics
  getOverviewAnalytics: (routerStrategy?: string) =>
    request<OverviewAnalyticsResponse>(
      `/api/v1/analytics/overview${buildQuery({ router_strategy: routerStrategy })}`
    ),
  getCostAnalytics: (routerStrategy?: string) =>
    request<CostAnalyticsResponse>(
      `/api/v1/analytics/cost${buildQuery({ router_strategy: routerStrategy })}`
    ),
  getPerformanceAnalytics: (routerStrategy?: string) =>
    request<PerformanceAnalyticsResponse>(
      `/api/v1/analytics/performance${buildQuery({ router_strategy: routerStrategy })}`
    ),
  getRoutingAnalytics: (routerStrategy?: string) =>
    request<RoutingQualityAnalyticsResponse>(
      `/api/v1/analytics/routing${buildQuery({ router_strategy: routerStrategy })}`
    ),

  // Shadow Routing
  listShadowDecisions: (params?: { agreement?: boolean; page?: number; page_size?: number }) =>
    request<PaginatedResponse<ShadowDecisionItem>>(
      `/api/v1/shadow${buildQuery({
        agreement: params?.agreement,
        page: params?.page ?? 1,
        page_size: params?.page_size ?? 40,
      })}`
    ),
  getShadowAnalytics: () => request<ShadowAnalyticsResponse>("/api/v1/shadow/analytics"),

  // Fallback Analytics
  getFallbackAnalytics: (params?: { trigger_type?: string; outcome?: string }) =>
    request<FallbackAnalyticsResponse>(
      `/api/v1/fallbacks${buildQuery({
        trigger_type: params?.trigger_type,
        outcome: params?.outcome,
      })}`
    ),

  // Datasets, Simulations & Experiments
  listDatasets: () => request<DatasetSummaryItem[]>("/api/v1/datasets"),
  runSimulation: (payload: SimulationRunPayload) =>
    request<SimulationRunItem>("/api/v1/simulations/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listSimulations: () => request<SimulationRunItem[]>("/api/v1/simulations"),
  runExperiment: (payload: ExperimentCreatePayload) =>
    request<ExperimentItem>("/api/v1/experiments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listExperiments: () => request<ExperimentItem[]>("/api/v1/experiments"),
  compareExperiments: (experimentAId: string, experimentBId: string) =>
    request<ExperimentComparisonResponse>(
      `/api/v1/experiments/compare${buildQuery({
        experiment_a_id: experimentAId,
        experiment_b_id: experimentBId,
      })}`
    ),
};
