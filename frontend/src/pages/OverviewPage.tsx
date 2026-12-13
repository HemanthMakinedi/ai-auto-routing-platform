import { useCallback, useEffect, useState } from "react";
import { Activity, Clock, DollarSign, Target } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { KpiCard } from "../components/KpiCard";
import type { OverviewAnalyticsResponse } from "../types/api";

export function OverviewPage() {
  const [overview, setOverview] = useState<OverviewAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getOverviewAnalytics();
      setOverview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview metrics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  if (loading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorBanner message={error} onRetry={() => void loadData()} />;
  if (!overview) {
    return (
      <EmptyState
        title="No routing data yet"
        description="Submit a query in Routing Playground or run an offline simulation to populate analytics."
      />
    );
  }

  const tierChartData = Object.entries(overview.requests_by_tier).map(([tier, count]) => ({
    tier,
    requests: count,
  }));

  const strategyChartData = Object.entries(overview.requests_by_strategy).map(
    ([strategy, count]) => ({ strategy, requests: count })
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Overview Dashboard</h1>
          <p className="text-xs text-slate-400">
            Real-time query classification, routing accuracy, cost savings, and latency optimization
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadData()}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          Refresh
        </button>
      </div>

      {/* Primary KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          title="Total Requests"
          value={overview.total_requests}
          subtitle={`${overview.completed_requests} completed · ${overview.failed_requests} failed · Fallback: ${overview.fallback_rate_percent.toFixed(1)}%`}
          accent="indigo"
          icon={<Activity className="h-4 w-4" />}
        />
        <KpiCard
          title="Routing Accuracy"
          value={`${overview.routing_accuracy_percent.toFixed(1)}%`}
          subtitle={`Acceptable: ${overview.acceptable_rate_percent.toFixed(1)}% · Quality: ${overview.avg_quality_score !== null ? overview.avg_quality_score.toFixed(2) : "N/A"}`}
          accent="emerald"
          icon={<Target className="h-4 w-4" />}
        />
        <KpiCard
          title="Cost Savings"
          value={`$${overview.cost_savings.toFixed(6)}`}
          subtitle={`Efficiency: ${overview.cost_efficiency_percent.toFixed(1)}% vs always-large ($${overview.potential_cost.toFixed(6)})`}
          accent="amber"
          icon={<DollarSign className="h-4 w-4" />}
        />
        <KpiCard
          title="Avg Latency"
          value={`${overview.avg_latency_ms.toFixed(1)} ms`}
          subtitle={`Overrouting: ${overview.overrouting_rate_percent.toFixed(1)}% · Underrouting: ${overview.underrouting_rate_percent.toFixed(1)}%`}
          accent="sky"
          icon={<Clock className="h-4 w-4" />}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">Routing Distribution by Tier</h2>
          <p className="mb-3 text-xs text-slate-400">
            Requests routed across small, medium, and large tiers
          </p>
          {tierChartData.length === 0 ? (
            <EmptyState
              title="No routed requests yet"
              description="Route queries in Routing Playground to inspect tier distribution."
            />
          ) : (
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={tierChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="tier" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="requests" name="Requests" fill="#6366f1" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">Cost Savings Trend ($)</h2>
          <p className="mb-3 text-xs text-slate-400">
            Actual cost vs potential always-large baseline and daily savings
          </p>
          {overview.daily_trends.length === 0 ? (
            <EmptyState
              title="No cost trends yet"
              description="Daily cost and savings trends appear after requests execute."
            />
          ) : (
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={overview.daily_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Area
                    type="monotone"
                    dataKey="potential_cost"
                    name="Potential Large Cost"
                    stroke="#94a3b8"
                    fill="#475569"
                    fillOpacity={0.2}
                  />
                  <Area
                    type="monotone"
                    dataKey="cost_savings"
                    name="Cost Savings"
                    stroke="#10b981"
                    fill="#10b981"
                    fillOpacity={0.25}
                  />
                  <Area
                    type="monotone"
                    dataKey="actual_cost"
                    name="Actual Cost"
                    stroke="#6366f1"
                    fill="#6366f1"
                    fillOpacity={0.2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">Latency Trend (ms)</h2>
          <p className="mb-3 text-xs text-slate-400">Daily average end-to-end latency</p>
          {overview.daily_trends.length === 0 ? (
            <EmptyState
              title="No latency trend yet"
              description="Submit queries to record response latency over time."
            />
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={overview.daily_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="avg_latency_ms"
                    name="Avg Latency (ms)"
                    stroke="#38bdf8"
                    strokeWidth={2}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="text-sm font-semibold text-slate-100">Requests by Strategy & Model</h2>
          <div className="mt-3 grid grid-cols-2 gap-4 text-xs">
            <div className="space-y-2">
              <div className="font-semibold text-slate-400">By Router Strategy</div>
              {strategyChartData.length === 0 ? (
                <p className="text-slate-500">None yet</p>
              ) : (
                strategyChartData.map((s) => (
                  <div
                    key={s.strategy}
                    className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5"
                  >
                    <span className="font-mono text-slate-200">{s.strategy}</span>
                    <span className="font-mono text-indigo-300">{s.requests}</span>
                  </div>
                ))
              )}
            </div>
            <div className="space-y-2">
              <div className="font-semibold text-slate-400">By Selected Model</div>
              {Object.entries(overview.requests_by_model).length === 0 ? (
                <p className="text-slate-500">None yet</p>
              ) : (
                Object.entries(overview.requests_by_model).map(([model, count]) => (
                  <div
                    key={model}
                    className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5"
                  >
                    <span className="truncate font-mono text-slate-200">{model}</span>
                    <span className="font-mono text-emerald-300">{count}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
