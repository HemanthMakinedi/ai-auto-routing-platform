import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { KpiCard } from "../components/KpiCard";
import { StatusBadge } from "../components/StatusBadge";
import type {
  CostAnalyticsResponse,
  PerformanceAnalyticsResponse,
  RoutingEvaluationItem,
  RoutingQualityAnalyticsResponse,
} from "../types/api";

export function RoutingAnalyticsPage() {
  const [routingStats, setRoutingStats] = useState<RoutingQualityAnalyticsResponse | null>(null);
  const [costStats, setCostStats] = useState<CostAnalyticsResponse | null>(null);
  const [perfStats, setPerfStats] = useState<PerformanceAnalyticsResponse | null>(null);
  const [evals, setEvals] = useState<RoutingEvaluationItem[]>([]);
  const [resultFilter, setResultFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rRes, cRes, pRes, eRes] = await Promise.all([
        apiClient.getRoutingAnalytics(),
        apiClient.getCostAnalytics(),
        apiClient.getPerformanceAnalytics(),
        apiClient.listEvaluations({ result: resultFilter || undefined }),
      ]);
      setRoutingStats(rRes);
      setCostStats(cRes);
      setPerfStats(pRes);
      setEvals(eRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load routing analytics.");
    } finally {
      setLoading(false);
    }
  }, [resultFilter]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  if (loading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorBanner message={error} onRetry={() => void loadAnalytics()} />;
  if (!routingStats || !costStats || !perfStats) {
    return (
      <EmptyState
        title="No routing evaluation data"
        description="Submit queries or experiments to generate routing evaluation metrics."
      />
    );
  }

  const evalBreakdownData = [
    { category: "Correct Routing", rate: routingStats.routing_accuracy_percent },
    { category: "Acceptable Routing", rate: routingStats.acceptable_routing_rate_percent },
    { category: "Incorrect Routing", rate: routingStats.incorrect_routing_rate_percent },
    { category: "Overrouting", rate: routingStats.overrouting_rate_percent },
    { category: "Underrouting", rate: routingStats.underrouting_rate_percent },
  ];

  const savingsByStrategy = Object.entries(costStats.savings_by_strategy).map(
    ([strategy, savings]) => ({ strategy, savings: Number(savings.toFixed(6)) })
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">
            Routing Evaluation & Cost Analytics
          </h1>
          <p className="text-xs text-slate-400">
            Correct, Acceptable, Incorrect, Overrouting, Underrouting rates, Cost Optimization, and Latency Percentiles
          </p>
        </div>
        <select
          aria-label="Filter evaluations by verdict"
          value={resultFilter}
          onChange={(e) => setResultFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200"
        >
          <option value="">All Verdicts</option>
          <option value="correct">Correct</option>
          <option value="acceptable">Acceptable</option>
          <option value="incorrect">Incorrect</option>
        </select>
      </div>

      {/* Routing Evaluation KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard
          title="Correct Routing"
          value={`${routingStats.routing_accuracy_percent.toFixed(1)}%`}
          subtitle={`${routingStats.correct_count} of ${routingStats.total_evaluations} evaluations`}
          accent="emerald"
        />
        <KpiCard
          title="Acceptable Routing"
          value={`${routingStats.acceptable_routing_rate_percent.toFixed(1)}%`}
          subtitle={`${routingStats.acceptable_count} 1-tier upward buffers`}
          accent="amber"
        />
        <KpiCard
          title="Incorrect Routing"
          value={`${routingStats.incorrect_routing_rate_percent.toFixed(1)}%`}
          subtitle={`${routingStats.incorrect_count} misrouted requests`}
          accent="rose"
        />
        <KpiCard
          title="Overrouting Rate"
          value={`${routingStats.overrouting_rate_percent.toFixed(1)}%`}
          subtitle={`${routingStats.overrouting_count} expensive escalations`}
          accent="amber"
        />
        <KpiCard
          title="Underrouting Rate"
          value={`${routingStats.underrouting_rate_percent.toFixed(1)}%`}
          subtitle={`${routingStats.underrouting_count} weak-tier risks · Quality: ${routingStats.avg_quality_score?.toFixed(2) ?? "N/A"}`}
          accent="rose"
        />
      </div>

      {/* Cost Optimization Breakdown + Latency Percentiles */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          title="Actual Cost"
          value={`$${costStats.actual_cost.toFixed(6)}`}
          subtitle="Real spent cost across selected tiers"
          accent="indigo"
        />
        <KpiCard
          title="Potential Cost (Large)"
          value={`$${costStats.potential_cost.toFixed(6)}`}
          subtitle="Baseline if always large model"
          accent="sky"
        />
        <KpiCard
          title="Net Cost Savings"
          value={`$${costStats.cost_savings.toFixed(6)}`}
          subtitle={`Cost Lost: $${costStats.cost_lost.toFixed(6)} · ${costStats.cost_efficiency_percent.toFixed(1)}% eff.`}
          accent="emerald"
        />
        <KpiCard
          title="P50 / P95 / P99 Latency"
          value={`${perfStats.p50_latency_ms.toFixed(0)} / ${perfStats.p95_latency_ms.toFixed(0)} / ${perfStats.p99_latency_ms.toFixed(0)} ms`}
          subtitle={`Timeout: ${perfStats.timeout_rate_percent.toFixed(1)}% · Error: ${perfStats.provider_error_rate_percent.toFixed(1)}%`}
          accent="amber"
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="mb-3 text-sm font-semibold text-slate-100">
            Routing Evaluation Rates (%)
          </h2>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={evalBreakdownData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="category" stroke="#94a3b8" fontSize={11} />
                <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="rate" name="Rate %" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h2 className="mb-3 text-sm font-semibold text-slate-100">
            Savings by Router Strategy ($)
          </h2>
          {savingsByStrategy.length === 0 ? (
            <EmptyState
              title="No strategy savings yet"
              description="Route queries using different strategies to compare cost savings."
            />
          ) : (
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={savingsByStrategy}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="strategy" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="savings" name="Savings ($)" fill="#10b981" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Tier Matrix & Evaluations Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="border-b border-slate-800 px-4 py-3 text-sm font-semibold text-slate-100">
          Recent Routing Evaluations ({evals.length})
        </div>
        {evals.length === 0 ? (
          <div className="p-4">
            <EmptyState
              title="No matching routing evaluations"
              description="Adjust verdict filters or route new queries."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                  <th className="px-4 py-2.5 font-medium">Request ID</th>
                  <th className="px-4 py-2.5 font-medium">Expected Tier</th>
                  <th className="px-4 py-2.5 font-medium">Selected Tier</th>
                  <th className="px-4 py-2.5 font-medium">Result</th>
                  <th className="px-4 py-2.5 font-medium">Quality Score</th>
                  <th className="px-4 py-2.5 font-medium">Explanation</th>
                </tr>
              </thead>
              <tbody>
                {evals.map((ev) => (
                  <tr key={ev.evaluation_id} className="border-b border-slate-800/70">
                    <td className="px-4 py-2.5 font-mono text-indigo-300">
                      {ev.request_id_str?.slice(0, 8) ?? "—"}…
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={ev.expected_tier} />
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={ev.selected_tier} />
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={ev.result} />
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-100">
                      {ev.quality_score.toFixed(2)}
                    </td>
                    <td className="px-4 py-2.5 text-slate-300">{ev.explanation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
