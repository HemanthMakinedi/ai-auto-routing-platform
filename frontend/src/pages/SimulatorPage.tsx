import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { KpiCard } from "../components/KpiCard";
import { StatusBadge } from "../components/StatusBadge";
import type { DatasetSummaryItem, RouterStrategy, SimulationRunItem } from "../types/api";

const TIER_COLORS: Record<string, string> = {
  small: "#10b981",
  medium: "#f59e0b",
  large: "#6366f1",
};

export const SimulatorPage: React.FC = () => {
  const [simulations, setSimulations] = useState<SimulationRunItem[]>([]);
  const [datasets, setDatasets] = useState<DatasetSummaryItem[]>([]);
  const [selectedSim, setSelectedSim] = useState<SimulationRunItem | null>(null);
  const [strategy, setStrategy] = useState<RouterStrategy>("hybrid");
  const [requestCount, setRequestCount] = useState<number>(100);
  const [datasetId, setDatasetId] = useState<string>("");
  const [faultRate, setFaultRate] = useState<number>(0.05);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [simRes, dsRes] = await Promise.all([
        apiClient.listSimulations(),
        apiClient.listDatasets(),
      ]);
      setSimulations(simRes);
      setDatasets(dsRes);
      if (simRes.length > 0) {
        setSelectedSim((prev) => prev ?? simRes[0]);
      }
      if (dsRes.length > 0 && !datasetId) {
        setDatasetId(dsRes[0].dataset_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load simulator runs");
    } finally {
      setLoading(false);
    }
  }, [datasetId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRunSimulation = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const created = await apiClient.runSimulation({
        strategy,
        request_count: requestCount,
        dataset_id: datasetId || undefined,
        simulated_fault_rate: faultRate,
      });
      setSelectedSim(created);
      const updated = await apiClient.listSimulations();
      setSimulations(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run offline simulation");
    } finally {
      setRunning(false);
    }
  };

  const tierDistributionData = useMemo(() => {
    if (!selectedSim) return [];
    return Object.entries(selectedSim.tier_distribution).map(([tier, count]) => ({
      name: tier,
      value: count,
      color: TIER_COLORS[tier] ?? "#64748b",
    }));
  }, [selectedSim]);

  const baselineComparisonData = useMemo(() => {
    if (!selectedSim) return [];
    return [
      {
        metric: "Estimated Cost ($ x 1000)",
        routed: Number((selectedSim.estimated_cost * 1000).toFixed(3)),
        baselineLarge: Number((selectedSim.baseline_large_cost * 1000).toFixed(3)),
      },
      {
        metric: "Avg Latency (ms)",
        routed: Number(selectedSim.estimated_latency_ms.toFixed(1)),
        baselineLarge: Number(selectedSim.baseline_large_latency_ms.toFixed(1)),
      },
    ];
  }, [selectedSim]);

  if (loading) return <LoadingSkeleton rows={6} />;

  const costSavingsPct =
    selectedSim && selectedSim.baseline_large_cost > 0
      ? (selectedSim.estimated_savings / selectedSim.baseline_large_cost) * 100
      : 0;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-100">Offline Routing Simulator</h2>
        <p className="text-xs text-slate-400">
          Replay 100, 500, or 1000 queries offline against the always_large_model baseline without consuming API credits
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      <form
        onSubmit={handleRunSimulation}
        className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4"
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="sim-strategy">
              Routing Strategy
            </label>
            <select
              id="sim-strategy"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as RouterStrategy)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            >
              <option value="hybrid">Hybrid</option>
              <option value="rule_based">RuleBased</option>
              <option value="scoring">Scoring</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="sim-count">
              Request Volume
            </label>
            <select
              id="sim-count"
              value={requestCount}
              onChange={(e) => setRequestCount(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            >
              <option value={100}>100 Requests</option>
              <option value={500}>500 Requests</option>
              <option value={1000}>1000 Requests</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="sim-dataset">
              Dataset Seed
            </label>
            <select
              id="sim-dataset"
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
            <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="sim-fault-rate">
              Simulated Fault Rate
            </label>
            <input
              id="sim-fault-rate"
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
            {running ? "Running Simulation..." : "Run Offline Simulation"}
          </button>
        </div>
      </form>

      {!selectedSim ? (
        <EmptyState
          title="No simulations executed yet"
          description="Run a 100, 500, or 1000 request simulation above to analyze tier distribution and baseline savings."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              title="Cost Savings vs Large"
              value={`$${selectedSim.estimated_savings.toFixed(6)}`}
              subtitle={`${costSavingsPct.toFixed(1)}% saved vs ${selectedSim.baseline_model_name}`}
              accent="emerald"
            />
            <KpiCard
              title="Latency Savings"
              value={`${selectedSim.estimated_latency_savings_ms.toFixed(1)} ms`}
              subtitle={`Avg ${selectedSim.estimated_latency_ms.toFixed(1)} ms vs ${selectedSim.baseline_large_latency_ms.toFixed(1)} ms`}
              accent="sky"
            />
            <KpiCard
              title="Quality Impact"
              value={`${(selectedSim.estimated_quality_impact * 100).toFixed(1)}%`}
              subtitle="Projected answer quality retention"
              accent="indigo"
            />
            <KpiCard
              title="Estimated Fallback Rate"
              value={`${selectedSim.estimated_fallback_rate.toFixed(1)}%`}
              subtitle={`${selectedSim.request_count} simulated requests`}
              accent="amber"
            />
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <h3 className="text-sm font-semibold text-slate-100 mb-4">Tier Distribution</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={tierDistributionData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      outerRadius={88}
                      isAnimationActive={false}
                      label
                    >
                      {tierDistributionData.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
              <h3 className="text-sm font-semibold text-slate-100 mb-4">
                Routed Strategy vs always_large_model Baseline
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={baselineComparisonData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="metric" tick={{ fontSize: 12, fill: "#94a3b8" }} />
                    <YAxis tick={{ fontSize: 12, fill: "#94a3b8" }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="routed" name="Auto-Routed" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar
                      dataKey="baselineLarge"
                      name="always_large_model"
                      fill="#64748b"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {selectedSim.trace_data && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-100">
                Persisted Simulation Trace Sample ({selectedSim.simulation_id})
              </h3>
              <p className="text-xs text-slate-400">
                Classification outputs, routing decisions, and candidate scores persisted for replay and auditability
              </p>
              <pre className="max-h-64 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-4 text-xs text-slate-200">
                {JSON.stringify(
                  {
                    classification_outputs:
                      selectedSim.trace_data.classification_outputs?.slice(0, 3) ?? [],
                    routing_decisions: selectedSim.trace_data.routing_decisions?.slice(0, 3) ?? [],
                    candidate_scores: selectedSim.trace_data.candidate_scores?.slice(0, 3) ?? [],
                  },
                  null,
                  2
                )}
              </pre>
            </div>
          )}

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 overflow-x-auto">
            <h3 className="text-sm font-semibold text-slate-100 mb-3">Simulation History</h3>
            <table className="min-w-full divide-y divide-slate-800 text-sm">
              <thead className="bg-slate-950/60 text-left text-xs font-semibold uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-3 py-2">Simulation ID</th>
                  <th className="px-3 py-2">Strategy</th>
                  <th className="px-3 py-2">Requests</th>
                  <th className="px-3 py-2">Est. Cost</th>
                  <th className="px-3 py-2">Est. Savings</th>
                  <th className="px-3 py-2">Latency Savings</th>
                  <th className="px-3 py-2">Quality Impact</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {simulations.map((sim) => (
                  <tr
                    key={sim.simulation_id}
                    onClick={() => setSelectedSim(sim)}
                    className={`cursor-pointer hover:bg-slate-800/40 ${
                      selectedSim.simulation_id === sim.simulation_id ? "bg-indigo-500/10" : ""
                    }`}
                  >
                    <td className="px-3 py-2 font-mono text-xs text-indigo-400">
                      {sim.simulation_id}
                    </td>
                    <td className="px-3 py-2">
                      <StatusBadge value={sim.strategy} />
                    </td>
                    <td className="px-3 py-2 text-slate-200">{sim.request_count}</td>
                    <td className="px-3 py-2 font-mono text-slate-200">${sim.estimated_cost.toFixed(6)}</td>
                    <td className="px-3 py-2 font-mono text-emerald-400">
                      ${sim.estimated_savings.toFixed(6)}
                    </td>
                    <td className="px-3 py-2 text-slate-200">{sim.estimated_latency_savings_ms.toFixed(1)} ms</td>
                    <td className="px-3 py-2 text-slate-200">{(sim.estimated_quality_impact * 100).toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
};
