import React, { useCallback, useEffect, useState } from "react";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { KpiCard } from "../components/KpiCard";
import { StatusBadge } from "../components/StatusBadge";
import type {
  LatencyClass,
  ModelCreatePayload,
  ModelRegistryItem,
  ModelStatus,
  ModelTier,
  ModelUpdatePayload,
} from "../types/api";

const INITIAL_CREATE_FORM: ModelCreatePayload = {
  model_name: "",
  provider: "mock",
  tier: "small",
  status: "enabled",
  context_window: 16384,
  cost_per_million_tokens: 0.2,
  latency_class: "low",
  estimated_latency_ms: 150,
  description: "",
};

export const ModelsRegistryPage: React.FC = () => {
  const [models, setModels] = useState<ModelRegistryItem[]>([]);
  const [tierFilter, setTierFilter] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [createForm, setCreateForm] = useState<ModelCreatePayload>(INITIAL_CREATE_FORM);
  const [editingModel, setEditingModel] = useState<ModelRegistryItem | null>(null);
  const [editForm, setEditForm] = useState<ModelUpdatePayload>({});

  const loadModels = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.listModels({
        tier: tierFilter || undefined,
        status: statusFilter || undefined,
      });
      setModels(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load model registry");
    } finally {
      setLoading(false);
    }
  }, [tierFilter, statusFilter]);

  useEffect(() => {
    void loadModels();
  }, [loadModels]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createForm.model_name.trim()) return;
    setSaving(true);
    setError(null);
    try {
      await apiClient.createModel({
        ...createForm,
        model_name: createForm.model_name.trim(),
        provider: createForm.provider.trim() || "mock",
        description: createForm.description?.trim() || undefined,
      });
      setCreateForm(INITIAL_CREATE_FORM);
      setShowCreateForm(false);
      await loadModels();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create model");
    } finally {
      setSaving(false);
    }
  };

  const openEditModal = (model: ModelRegistryItem) => {
    setEditingModel(model);
    setEditForm({
      tier: model.tier,
      status: model.status,
      context_window: model.context_window,
      cost_per_million_tokens: model.cost_per_million_tokens,
      latency_class: model.latency_class,
      estimated_latency_ms: model.estimated_latency_ms,
      description: model.description ?? "",
    });
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingModel) return;
    setSaving(true);
    setError(null);
    try {
      await apiClient.updateModel(editingModel.model_id, editForm);
      setEditingModel(null);
      await loadModels();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update model");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleStatus = async (model: ModelRegistryItem) => {
    setSaving(true);
    setError(null);
    try {
      if (model.status === "enabled") {
        await apiClient.disableModel(model.model_id);
      } else {
        await apiClient.enableModel(model.model_id);
      }
      await loadModels();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update model status");
    } finally {
      setSaving(false);
    }
  };

  const enabledCount = models.filter((m) => m.status === "enabled").length;
  const smallCount = models.filter((m) => m.tier === "small").length;
  const mediumCount = models.filter((m) => m.tier === "medium").length;
  const largeCount = models.filter((m) => m.tier === "large").length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-100">Model Registry</h2>
          <p className="text-xs text-slate-400">
            Manage small, medium, and large tier models, pricing, latency classes, and active availability
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreateForm((prev) => !prev)}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          {showCreateForm ? "Cancel" : "+ Register Model"}
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadModels} />}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard title="Registered Models" value={models.length} subtitle={`${enabledCount} enabled`} accent="indigo" />
        <KpiCard title="Small Tier" value={smallCount} subtitle="Low cost & low latency" accent="emerald" />
        <KpiCard title="Medium Tier" value={mediumCount} subtitle="Balanced reasoning" accent="amber" />
        <KpiCard title="Large Tier" value={largeCount} subtitle="Complex reasoning & fallback" accent="sky" />
      </div>

      {showCreateForm && (
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-indigo-500/40 bg-slate-900/80 p-5 space-y-4"
        >
          <h3 className="text-sm font-semibold text-slate-100">Register New Model</h3>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="create-model-name">
                Model Name
              </label>
              <input
                id="create-model-name"
                type="text"
                required
                value={createForm.model_name}
                onChange={(e) => setCreateForm({ ...createForm, model_name: e.target.value })}
                placeholder="e.g. fast-nano-v1"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="create-provider">
                Provider
              </label>
              <input
                id="create-provider"
                type="text"
                required
                value={createForm.provider}
                onChange={(e) => setCreateForm({ ...createForm, provider: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="create-tier">
                Tier
              </label>
              <select
                id="create-tier"
                value={createForm.tier}
                onChange={(e) => setCreateForm({ ...createForm, tier: e.target.value as ModelTier })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              >
                <option value="small">Small</option>
                <option value="medium">Medium</option>
                <option value="large">Large</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="create-latency-class">
                Latency Class
              </label>
              <select
                id="create-latency-class"
                value={createForm.latency_class}
                onChange={(e) =>
                  setCreateForm({ ...createForm, latency_class: e.target.value as LatencyClass })
                }
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="create-cost">
                Cost / 1M Tokens ($)
              </label>
              <input
                id="create-cost"
                type="number"
                step="0.01"
                min="0"
                required
                value={createForm.cost_per_million_tokens}
                onChange={(e) =>
                  setCreateForm({ ...createForm, cost_per_million_tokens: Number(e.target.value) })
                }
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="create-context">
                Context Window
              </label>
              <input
                id="create-context"
                type="number"
                min="512"
                required
                value={createForm.context_window}
                onChange={(e) =>
                  setCreateForm({ ...createForm, context_window: Number(e.target.value) })
                }
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="create-latency-ms">
                Est. Latency (ms)
              </label>
              <input
                id="create-latency-ms"
                type="number"
                min="1"
                required
                value={createForm.estimated_latency_ms}
                onChange={(e) =>
                  setCreateForm({ ...createForm, estimated_latency_ms: Number(e.target.value) })
                }
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="create-description">
                Description
              </label>
              <input
                id="create-description"
                type="text"
                value={createForm.description ?? ""}
                onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
                placeholder="Optional capabilities summary"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
          </div>
          <div className="flex justify-end gap-3">
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {saving ? "Saving..." : "Save Model"}
            </button>
          </div>
        </form>
      )}

      {editingModel && (
        <form
          onSubmit={handleUpdate}
          className="rounded-xl border border-amber-500/40 bg-slate-900/80 p-5 space-y-4"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-100">
              Edit Model: <span className="font-mono">{editingModel.model_name}</span>
            </h3>
            <button
              type="button"
              onClick={() => setEditingModel(null)}
              className="text-xs font-medium text-slate-400 hover:text-slate-100"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="edit-tier">
                Tier
              </label>
              <select
                id="edit-tier"
                value={editForm.tier ?? editingModel.tier}
                onChange={(e) => setEditForm({ ...editForm, tier: e.target.value as ModelTier })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              >
                <option value="small">Small</option>
                <option value="medium">Medium</option>
                <option value="large">Large</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="edit-cost">
                Cost / 1M Tokens ($)
              </label>
              <input
                id="edit-cost"
                type="number"
                step="0.01"
                min="0"
                value={editForm.cost_per_million_tokens ?? editingModel.cost_per_million_tokens}
                onChange={(e) =>
                  setEditForm({ ...editForm, cost_per_million_tokens: Number(e.target.value) })
                }
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="edit-latency-ms">
                Est. Latency (ms)
              </label>
              <input
                id="edit-latency-ms"
                type="number"
                min="1"
                value={editForm.estimated_latency_ms ?? editingModel.estimated_latency_ms}
                onChange={(e) =>
                  setEditForm({ ...editForm, estimated_latency_ms: Number(e.target.value) })
                }
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="edit-context">
                Context Window
              </label>
              <input
                id="edit-context"
                type="number"
                min="512"
                value={editForm.context_window ?? editingModel.context_window}
                onChange={(e) =>
                  setEditForm({ ...editForm, context_window: Number(e.target.value) })
                }
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="edit-status">
                Status
              </label>
              <select
                id="edit-status"
                value={editForm.status ?? editingModel.status}
                onChange={(e) => setEditForm({ ...editForm, status: e.target.value as ModelStatus })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              >
                <option value="enabled">Enabled</option>
                <option value="disabled">Disabled</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1" htmlFor="edit-description">
                Description
              </label>
              <input
                id="edit-description"
                type="text"
                value={editForm.description ?? ""}
                onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
          </div>
          <div className="flex justify-end gap-3">
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-500 disabled:opacity-50"
            >
              {saving ? "Updating..." : "Update Model"}
            </button>
          </div>
        </form>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Filter by tier"
              value={tierFilter}
              onChange={(e) => setTierFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
            >
              <option value="">All Tiers</option>
              <option value="small">Small</option>
              <option value="medium">Medium</option>
              <option value="large">Large</option>
            </select>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
            >
              <option value="">All Statuses</option>
              <option value="enabled">Enabled</option>
              <option value="disabled">Disabled</option>
            </select>
          </div>
          <button
            type="button"
            onClick={() => void loadModels()}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
          >
            Refresh
          </button>
        </div>

        {loading ? (
          <LoadingSkeleton rows={5} />
        ) : models.length === 0 ? (
          <EmptyState
            title="No models registered"
            description="Register a model or clear filters to inspect routing targets."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-800 text-sm">
              <thead className="bg-slate-950/60 text-left text-xs font-semibold uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-3 py-2.5">Model</th>
                  <th className="px-3 py-2.5">Provider</th>
                  <th className="px-3 py-2.5">Tier</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Cost / 1M</th>
                  <th className="px-3 py-2.5">Latency</th>
                  <th className="px-3 py-2.5">Context</th>
                  <th className="px-3 py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {models.map((m) => (
                  <tr key={m.model_id} className="hover:bg-slate-800/40">
                    <td className="px-3 py-2.5">
                      <div className="font-semibold text-slate-100">{m.model_name}</div>
                      {m.description && <div className="text-xs text-slate-400">{m.description}</div>}
                    </td>
                    <td className="px-3 py-2.5 text-slate-300">{m.provider}</td>
                    <td className="px-3 py-2.5">
                      <StatusBadge value={m.tier} />
                    </td>
                    <td className="px-3 py-2.5">
                      <StatusBadge value={m.status} />
                    </td>
                    <td className="px-3 py-2.5 font-mono text-slate-200">
                      ${m.cost_per_million_tokens.toFixed(2)}
                    </td>
                    <td className="px-3 py-2.5 text-slate-300">
                      <div className="flex items-center gap-2">
                        <StatusBadge value={m.latency_class} />
                        <span className="text-xs">{m.estimated_latency_ms} ms</span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-xs text-slate-300">
                      {m.context_window.toLocaleString()}
                    </td>
                    <td className="px-3 py-2.5 text-right space-x-2">
                      <button
                        type="button"
                        onClick={() => openEditModal(m)}
                        className="rounded border border-slate-700 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-800"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        disabled={saving}
                        onClick={() => void handleToggleStatus(m)}
                        className={`rounded px-2.5 py-1 text-xs font-medium ${
                          m.status === "enabled"
                            ? "border border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20"
                            : "border border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
                        }`}
                      >
                        {m.status === "enabled" ? "Disable" : "Enable"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
