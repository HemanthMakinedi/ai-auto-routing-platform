import React, { useCallback, useEffect, useState } from "react";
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
import type { FallbackAnalyticsResponse } from "../types/api";

export const FallbacksPage: React.FC = () => {
  const [data, setData] = useState<FallbackAnalyticsResponse | null>(null);
  const [triggerFilter, setTriggerFilter] = useState<string>("");
  const [outcomeFilter, setOutcomeFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getFallbackAnalytics({
        trigger_type: triggerFilter || undefined,
        outcome: outcomeFilter || undefined,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load fallback analytics");
    } finally {
      setLoading(false);
    }
  }, [triggerFilter, outcomeFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  if (loading) return <LoadingSkeleton rows={6} />;

  const triggerData = data
    ? Object.entries(data.by_trigger).map(([trigger, count]) => ({ trigger, count }))
    : [];
  const actionData = data
    ? Object.entries(data.by_action).map(([action, count]) => ({ action, count }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-100">Fallback &amp; Recovery Analytics</h2>
          <p className="text-xs text-slate-400">
            Track timeout, rate-limit, and provider error triggers along with retry, escalation, and recovery outcomes
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by trigger"
            value={triggerFilter}
            onChange={(e) => setTriggerFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
          >
            <option value="">All Triggers</option>
            <option value="timeout">Timeout</option>
            <option value="rate_limit">Rate Limit</option>
            <option value="provider_error">Provider Error</option>
          </select>
          <select
            aria-label="Filter by outcome"
            value={outcomeFilter}
            onChange={(e) => setOutcomeFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
          >
            <option value="">All Outcomes</option>
            <option value="recovered">Recovered</option>
            <option value="partially_recovered">Partially Recovered</option>
            <option value="failed">Failed</option>
          </select>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {data && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <KpiCard title="Fallback Events" value={data.total_events} accent="indigo" />
            <KpiCard title="Recovered" value={data.recovered_count} accent="emerald" />
            <KpiCard
              title="Partially Recovered"
              value={data.partially_recovered_count}
              accent="amber"
            />
            <KpiCard title="Failed" value={data.failed_count} accent="rose" />
            <KpiCard
              title="Recovery Success Rate"
              value={`${data.recovery_success_rate_percent.toFixed(1)}%`}
              subtitle={`Avg ${data.avg_recovery_latency_ms.toFixed(1)} ms`}
              accent="sky"
            />
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <h3 className="text-sm font-semibold text-slate-100 mb-4">Events by Failure Trigger</h3>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={triggerData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="trigger" tick={{ fontSize: 12, fill: "#94a3b8" }} />
                    <YAxis tick={{ fontSize: 12, fill: "#94a3b8" }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Events" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <h3 className="text-sm font-semibold text-slate-100 mb-4">Events by Recovery Action</h3>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={actionData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="action" tick={{ fontSize: 12, fill: "#94a3b8" }} />
                    <YAxis tick={{ fontSize: 12, fill: "#94a3b8" }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Events" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {data.events.length === 0 ? (
            <EmptyState
              title="No fallback events recorded"
              description="Simulate a timeout, rate limit, or provider error in the Routing Playground to inspect fallback recovery."
            />
          ) : (
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 overflow-x-auto">
              <h3 className="text-sm font-semibold text-slate-100 mb-3">Fallback Event Log</h3>
              <table className="min-w-full divide-y divide-slate-800 text-sm">
                <thead className="bg-slate-950/60 text-left text-xs font-semibold uppercase tracking-wide text-slate-400">
                  <tr>
                    <th className="px-3 py-2">Request ID</th>
                    <th className="px-3 py-2">Trigger</th>
                    <th className="px-3 py-2">Action</th>
                    <th className="px-3 py-2">Outcome</th>
                    <th className="px-3 py-2">Original → Fallback Model</th>
                    <th className="px-3 py-2">Recovery Latency</th>
                    <th className="px-3 py-2">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {data.events.map((ev) => (
                    <tr key={ev.event_id} className="hover:bg-slate-800/40">
                      <td className="px-3 py-2 font-mono text-xs text-slate-400">
                        {ev.request_id_str}
                      </td>
                      <td className="px-3 py-2">
                        <StatusBadge value={ev.trigger_type} />
                      </td>
                      <td className="px-3 py-2">
                        <StatusBadge value={ev.action_taken} />
                      </td>
                      <td className="px-3 py-2">
                        <StatusBadge value={ev.outcome} />
                      </td>
                      <td className="px-3 py-2 text-xs text-slate-300">
                        {ev.original_model} → <strong>{ev.fallback_model}</strong>
                      </td>
                      <td className="px-3 py-2 font-mono text-xs text-slate-300">
                        {ev.recovery_latency.toFixed(1)} ms
                      </td>
                      <td className="px-3 py-2 text-xs text-slate-400">{ev.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
};
