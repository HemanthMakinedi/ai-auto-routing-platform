import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { KpiCard } from "../components/KpiCard";
import { StatusBadge } from "../components/StatusBadge";
import type { ShadowAnalyticsResponse, ShadowDecisionItem } from "../types/api";

export const ShadowPage: React.FC = () => {
  const [analytics, setAnalytics] = useState<ShadowAnalyticsResponse | null>(null);
  const [decisions, setDecisions] = useState<ShadowDecisionItem[]>([]);
  const [agreementFilter, setAgreementFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [stats, list] = await Promise.all([
        apiClient.getShadowAnalytics(),
        apiClient.listShadowDecisions({
          agreement:
            agreementFilter === "" ? undefined : agreementFilter === "agree",
          page_size: 25,
        }),
      ]);
      setAnalytics(stats);
      setDecisions(list.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load shadow routing analytics");
    } finally {
      setLoading(false);
    }
  }, [agreementFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  if (loading) return <LoadingSkeleton rows={6} />;

  const divergenceChart = analytics
    ? [
        { metric: "Exact Agreement", count: analytics.exact_agreements },
        { metric: "Disagreements", count: analytics.disagreements },
        { metric: "Tier Drift", count: analytics.tier_difference_count },
        { metric: "Model Drift", count: analytics.model_difference_count },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-100">Shadow Routing Comparison</h2>
          <p className="text-xs text-slate-400">
            Compare live actual routes against observational shadow routes for safe strategy rollout
          </p>
        </div>
        <select
          aria-label="Filter shadow agreement"
          value={agreementFilter}
          onChange={(e) => setAgreementFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
        >
          <option value="">All Shadow Comparisons</option>
          <option value="agree">Exact Agreement Only</option>
          <option value="disagree">Drift / Disagreements Only</option>
        </select>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {analytics && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <KpiCard
            title="Agreement Rate"
            value={`${analytics.agreement_rate_percent.toFixed(1)}%`}
            subtitle={`${analytics.exact_agreements}/${analytics.total_comparisons} exact matches`}
            accent="emerald"
          />
          <KpiCard
            title="Tier Drift Rate"
            value={`${analytics.tier_difference_rate_percent.toFixed(1)}%`}
            subtitle={`${analytics.tier_difference_count} tier differences`}
            accent="amber"
          />
          <KpiCard
            title="Model Drift Rate"
            value={`${analytics.model_difference_rate_percent.toFixed(1)}%`}
            subtitle={`${analytics.model_difference_count} model differences`}
            accent="rose"
          />
          <KpiCard
            title="Avg Cost Delta"
            value={`$${analytics.avg_cost_delta.toFixed(6)}`}
            subtitle="Shadow - Actual cost"
            accent="indigo"
          />
          <KpiCard
            title="Avg Latency Delta"
            value={`${analytics.avg_latency_delta_ms.toFixed(1)} ms`}
            subtitle="Shadow - Actual latency"
            accent="sky"
          />
        </div>
      )}

      {analytics && analytics.total_comparisons > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h3 className="text-sm font-semibold text-slate-100 mb-4">
            Shadow Agreement &amp; Routing Drift Breakdown
          </h3>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={divergenceChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="metric" tick={{ fontSize: 12, fill: "#94a3b8" }} />
                <YAxis tick={{ fontSize: 12, fill: "#94a3b8" }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="count" name="Comparisons" fill="#6366f1" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {decisions.length === 0 ? (
        <EmptyState
          title="No shadow routing comparisons recorded"
          description="Submit queries in the Routing Playground with Shadow Routing enabled to inspect side-by-side route deltas."
        />
      ) : (
        <div className="space-y-4">
          {decisions.map((item) => {
            const actualTier = String(
              item.actual_decision.tier ?? item.actual_decision.selected_tier ?? "-"
            );
            const actualModel = String(
              item.actual_decision.model ?? item.actual_decision.selected_model ?? "-"
            );
            const actualReason = String(
              item.actual_decision.reason ?? item.actual_decision.decision_reason ?? ""
            );
            const shadowTier = String(
              item.shadow_decision.tier ?? item.shadow_decision.selected_tier ?? "-"
            );
            const shadowModel = String(
              item.shadow_decision.model ?? item.shadow_decision.selected_model ?? "-"
            );
            const shadowReason = String(
              item.shadow_decision.reason ?? item.shadow_decision.decision_reason ?? ""
            );
            return (
              <div
                key={item.shadow_id}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-slate-400">{item.request_id_str}</span>
                    <StatusBadge value={item.agreement ? "agree" : "drift"} />
                    {item.tier_difference && <StatusBadge value="tier_drift" />}
                    {item.model_difference && <StatusBadge value="model_drift" />}
                  </div>
                  <div className="flex items-center gap-4 text-xs text-slate-400">
                    <span>
                      Cost Delta:{" "}
                      <strong className="font-mono text-slate-100">
                        ${item.cost_delta.toFixed(6)}
                      </strong>
                    </span>
                    <span>
                      Latency Delta:{" "}
                      <strong className="font-mono text-slate-100">
                        {item.latency_delta.toFixed(1)} ms
                      </strong>
                    </span>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-semibold uppercase tracking-wide text-emerald-400">
                        Actual Route ({item.actual_router})
                      </span>
                      <StatusBadge value={actualTier} />
                    </div>
                    <p className="text-sm font-semibold text-slate-100">{actualModel}</p>
                    <p className="mt-1 text-xs text-slate-400">
                      {actualReason}
                    </p>
                  </div>

                  <div className="rounded-lg border border-indigo-500/30 bg-indigo-500/5 p-4">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-semibold uppercase tracking-wide text-indigo-400">
                        Shadow Route ({item.shadow_router})
                      </span>
                      <StatusBadge value={shadowTier} />
                    </div>
                    <p className="text-sm font-semibold text-slate-100">{shadowModel}</p>
                    <p className="mt-1 text-xs text-slate-400">
                      {shadowReason}
                    </p>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
