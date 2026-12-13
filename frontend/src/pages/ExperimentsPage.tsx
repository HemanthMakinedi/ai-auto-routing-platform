import React, { useCallback, useEffect, useMemo, useState } from "react";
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
import type {
  DatasetSummaryItem,
  ExperimentComparisonResponse,
  ExperimentItem,
  RouterStrategy,
} from "../types/api";

export const ExperimentsPage: React.FC = () => {
  const [experiments, setExperiments] = useState<ExperimentItem[]>([]);
  const [datasets, setDatasets] = useState<DatasetSummaryItem[]>([]);
  const [experimentName, setExperimentName] = useState("Routing Strategy Benchmark");
  const [strategy, setStrategy] = useState<RouterStrategy>("hybrid");
  const [version, setVersion] = useState("v1.0");
  const [datasetId, setDatasetId] = useState<string>("");
  const [faultRate, setFaultRate] = useState(0.05);
  const [expAId, setExpAId] = useState<string>("");
  const [expBId, setExpBId] = useState<string>("");
  const [comparison, setComparison] = useState<ExperimentComparisonResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [expRes, dsRes] = await Promise.all([
        apiClient.listExperiments(),
        apiClient.listDatasets(),
      ]);
      setExperiments(expRes);
      setDatasets(dsRes);
      if (dsRes.length > 0 && !datasetId) {
        setDatasetId(dsRes[0].dataset_id);
      }
      if (expRes.length >= 2) {
        setExpAId((prev) => prev || expRes[0].experiment_id);
        setExpBId((prev) => prev || expRes[1].experiment_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load experiments");
    } finally {
      setLoading(false);
    }
  }, [datasetId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRunExperiment = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    setError(null);
    try {
      await apiClient.runExperiment({
        experiment_name: experimentName.trim() || `${strategy} experiment`,
        strategy,
        version: version.trim() || "v1.0",
        dataset_id: datasetId || undefined,
        simulated_fault_rate: faultRate,
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run experiment");
    } finally {
      setRunning(false);
    }
  };

  const handleCompare = async () => {
    if (!expAId || !expBId) return;
    setComparing(true);
    setError(null);
    try {
      const res = await apiClient.compareExperiments(expAId, expBId);
      setComparison(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compare experiments");
    } finally {
      setComparing(false);
    }
  };

  const strategyComparisonChart = useMemo(() => {
    return experiments
      .filter((e) => e.results.length > 0)
      .slice(0, 8)
      .map((e) => {
        const latest = e.results[0];
        return {
          name: `${e.strategy} (${e.version})`,
          accuracy: Number((latest.accuracy * 100).toFixed(1)),
          costSavings: Number((latest.cost_savings * 1000).toFixed(3)),
          latencySavings: Number(latest.latency_savings.toFixed(1)),
          fallbackRate: Number((latest.fallback_rate * 100).toFixed(1)),
        };
      });
  }, [experiments]);

  const deltaChartData = useMemo(() => {
    if (!comparison) return [];
    return [
      { metric: "Accuracy Delta (%)", delta: Number((comparison.accuracy_delta * 100).toFixed(2)) },
      { metric: "Quality Delta (%)", delta: Number((comparison.quality_delta * 100).toFixed(2)) },
      { metric: "Fallback Delta (%)", delta: Number((comparison.fallback_delta * 100).toFixed(2)) },
      { metric: "Latency Delta (ms)", delta: Number(comparison.latency_delta.toFixed(2)) },
    ];
  }, [comparison]);

  if (loading) return <LoadingSkeleton rows={6} />;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-100">Experiment Lab</h2>
        <p className="text-xs text-slate-400">
          Benchmark and compare RuleBased, Scoring, and Hybrid routing strategies across versioned datasets
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      <form
        onSubmit={handleRunExperiment}
        className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4"
      >
        <h3 className="text-sm font-semibold text-slate-100">Run New Routing Experiment</h3>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="exp-name">
              Experiment Name
            </label>
            <input
              id="exp-name"
              type="text"
              value={experimentName}
              onChange={(e) => setExperimentName(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="exp-strategy">
              Strategy
            </label>
            <select
              id="exp-strategy"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as RouterStrategy)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            >
              <option value="rule_based">RuleBased</option>
              <option value="scoring">Scoring</option>
              <option value="hybrid">Hybrid</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="exp-version">
              Version
            </label>
            <input
              id="exp-version"
              type="text"
              value={version}
              onChange={(e) => setVersion(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="exp-dataset">
              Benchmark Dataset
            </label>
            <select
              id="exp-dataset"
              value={datasetId}
              onChange={(e) => setDatasetId(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            >
              {datasets.map((ds) => (
                <option key={ds.dataset_id} value={ds.dataset_id}>
                  {ds.dataset_name} ({ds.dataset_version})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="exp-fault-rate">
              Fault Rate (0-1)
            </label>
            <input
              id="exp-fault-rate"
              type="number"
              min="0"
              max="1"
              step="0.05"
              value={faultRate}
              onChange={(e) => setFaultRate(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            />
          </div>
        </div>
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={running}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {running ? "Executing Experiment..." : "Run Experiment"}
          </button>
        </div>
      </form>

      {experiments.length === 0 ? (
        <EmptyState
          title="No experiments recorded"
          description="Run RuleBased, Scoring, and Hybrid experiments above to compare routing performance."
        />
      ) : (
        <>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
            <h3 className="text-sm font-semibold text-slate-100 mb-4">
              Strategy Comparison (RuleBased vs Scoring vs Hybrid)
            </h3>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={strategyComparisonChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#94a3b8" }} />
                  <YAxis tick={{ fontSize: 12, fill: "#94a3b8" }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="accuracy" name="Accuracy (%)" fill="#6366f1" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="fallbackRate" name="Fallback Rate (%)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-100">Experiment A vs Experiment B Deltas</h3>
                <p className="text-xs text-slate-400">
                  Measure accuracy, cost, latency, quality, and fallback deltas between two strategy runs
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Experiment A"
                  value={expAId}
                  onChange={(e) => setExpAId(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
                >
                  {experiments.map((e) => (
                    <option key={e.experiment_id} value={e.experiment_id}>
                      A: {e.experiment_name} ({e.strategy} {e.version})
                    </option>
                  ))}
                </select>
                <span className="text-xs font-semibold text-slate-500">vs</span>
                <select
                  aria-label="Experiment B"
                  value={expBId}
                  onChange={(e) => setExpBId(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
                >
                  {experiments.map((e) => (
                    <option key={e.experiment_id} value={e.experiment_id}>
                      B: {e.experiment_name} ({e.strategy} {e.version})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={comparing || !expAId || !expBId}
                  onClick={() => void handleCompare()}
                  className="rounded-lg bg-indigo-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
                >
                  {comparing ? "Comparing..." : "Compare"}
                </button>
              </div>
            </div>

            {comparison && (
              <div className="space-y-4 pt-2 border-t border-slate-800">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
                  <KpiCard
                    title="Accuracy Delta"
                    value={`${(comparison.accuracy_delta * 100).toFixed(1)}%`}
                    subtitle={`Winner: ${comparison.winner}`}
                    accent={comparison.accuracy_delta >= 0 ? "emerald" : "rose"}
                  />
                  <KpiCard
                    title="Cost Delta"
                    value={`$${comparison.cost_delta.toFixed(6)}`}
                    subtitle={`Savings Δ: $${comparison.cost_savings_delta.toFixed(6)}`}
                    accent="indigo"
                  />
                  <KpiCard
                    title="Latency Delta"
                    value={`${comparison.latency_delta.toFixed(1)} ms`}
                    subtitle={`Savings Δ: ${comparison.latency_savings_delta.toFixed(1)} ms`}
                    accent="sky"
                  />
                  <KpiCard
                    title="Quality Delta"
                    value={comparison.quality_delta.toFixed(3)}
                    subtitle="Normalized 0-1 scale"
                    accent="amber"
                  />
                  <KpiCard
                    title="Fallback Delta"
                    value={`${(comparison.fallback_delta * 100).toFixed(1)}%`}
                    subtitle="Recovery trigger shift"
                    accent="rose"
                  />
                </div>

                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={deltaChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="metric" tick={{ fontSize: 12, fill: "#94a3b8" }} />
                      <YAxis tick={{ fontSize: 12, fill: "#94a3b8" }} />
                      <Tooltip />
                      <Bar dataKey="delta" name="Delta (B - A)" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-100 mb-3">Recorded Experiments</h3>
            <table className="min-w-full divide-y divide-slate-800 text-sm">
              <thead className="bg-slate-950/60 text-left text-xs font-semibold uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-3 py-2">Experiment</th>
                  <th className="px-3 py-2">Strategy</th>
                  <th className="px-3 py-2">Version</th>
                  <th className="px-3 py-2">Accuracy</th>
                  <th className="px-3 py-2">Cost Savings</th>
                  <th className="px-3 py-2">Avg Latency</th>
                  <th className="px-3 py-2">Fallback Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {experiments.map((exp) => {
                  const res = exp.results[0];
                  return (
                    <tr key={exp.experiment_id} className="hover:bg-slate-800/40">
                      <td className="px-3 py-2 font-medium text-slate-100">{exp.experiment_name}</td>
                      <td className="px-3 py-2">
                        <StatusBadge value={exp.strategy} />
                      </td>
                      <td className="px-3 py-2 font-mono text-xs text-slate-300">{exp.version}</td>
                      <td className="px-3 py-2 text-slate-200">
                        {res ? `${(res.accuracy * 100).toFixed(1)}%` : "-"}
                      </td>
                      <td className="px-3 py-2 font-mono text-emerald-400">
                        {res ? `$${res.cost_savings.toFixed(6)}` : "-"}
                      </td>
                      <td className="px-3 py-2 text-slate-200">{res ? `${res.avg_latency_ms.toFixed(1)} ms` : "-"}</td>
                      <td className="px-3 py-2 text-slate-200">
                        {res ? `${(res.fallback_rate * 100).toFixed(1)}%` : "-"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
};
