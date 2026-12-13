import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
} from "lucide-react";
import { apiClient } from "../api/client";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/FeedbackStates";
import { StatusBadge } from "../components/StatusBadge";
import type { RoutingRequestDetail, RoutingRequestSummary } from "../types/api";

interface TraceExplorerPageProps {
  initialRequestId?: string | null;
}

interface TimelineStage {
  id: string;
  title: string;
  badge: string;
  summary: string;
  details: Record<string, unknown>;
}

function buildStages(detail: RoutingRequestDetail): TimelineStage[] {
  const art = detail.artifacts[0];
  const decision = detail.decisions[0];
  const fb = detail.fallback_events[0];
  const evalItem = detail.evaluations[0];

  return [
    {
      id: "query",
      title: "1. Query",
      badge: detail.request_id.slice(0, 8),
      summary: detail.query,
      details: {
        request_id: detail.request_id,
        query: detail.query,
        router_strategy: detail.router_strategy,
        created_at: detail.created_at,
      },
    },
    {
      id: "features",
      title: "2. Features",
      badge: `${String((detail.feature_values?.features as Record<string, unknown> | undefined)?.word_count ?? "—")} words`,
      summary: "Extracted query length, reasoning cues, constraints, and output complexity.",
      details: detail.feature_values ?? {},
    },
    {
      id: "classification",
      title: "3. Complexity Classification",
      badge: detail.classification,
      summary: detail.classification_reason,
      details: (art?.classifier_output as Record<string, unknown>) ?? {
        classification: detail.classification,
        complexity_score: detail.complexity_score,
        confidence: detail.confidence,
      },
    },
    {
      id: "scoring",
      title: "4. Router Scoring",
      badge: detail.router_strategy,
      summary: decision?.decision_reason ?? "Evaluated enabled models in registry.",
      details: {
        router_scores: art?.router_scores ?? {},
        candidate_scores: art?.candidate_scores ?? {},
        rejection_reasons: art?.rejection_reasons ?? {},
        candidate_models_count: art?.candidate_models.length ?? 0,
      },
    },
    {
      id: "selected_tier",
      title: "5. Selected Tier",
      badge: `${detail.selected_tier} · ${detail.selected_model}`,
      summary: `Routed to ${detail.selected_model} (${detail.selected_tier} tier) with confidence ${(detail.confidence * 100).toFixed(0)}%.`,
      details: {
        selected_tier: detail.selected_tier,
        selected_model: detail.selected_model,
        shadow_decisions: detail.shadow_decisions,
      },
    },
    {
      id: "fallback",
      title: "6. Fallback",
      badge: fb ? fb.outcome : "none",
      summary: fb
        ? `${fb.trigger_type} -> ${fb.action_taken} (${fb.fallback_model}, ${fb.recovery_latency.toFixed(1)} ms)`
        : "Primary execution succeeded without triggering fallback.",
      details: fb
        ? {
            trigger_type: fb.trigger_type,
            action_taken: fb.action_taken,
            outcome: fb.outcome,
            original_model: fb.original_model,
            fallback_model: fb.fallback_model,
            recovery_latency: fb.recovery_latency,
            reason: fb.reason,
          }
        : { fallback_used: false },
    },
    {
      id: "result",
      title: "7. Result",
      badge: evalItem ? `${detail.status} · ${evalItem.result}` : detail.status,
      summary: detail.response_text ?? `Completed in ${detail.latency.toFixed(1)} ms`,
      details: {
        status: detail.status,
        latency_ms: detail.latency,
        actual_cost: detail.cost,
        cost_if_large: detail.cost_if_large,
        cost_savings: detail.cost_savings,
        evaluation: evalItem ?? null,
        response_text: detail.response_text,
      },
    },
  ];
}

export function TraceExplorerPage({ initialRequestId }: TraceExplorerPageProps) {
  const [routes, setRoutes] = useState<RoutingRequestSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>(initialRequestId ?? "");
  const [detail, setDetail] = useState<RoutingRequestDetail | null>(null);
  const [activeIdx, setActiveIdx] = useState(0);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({
    query: true,
    scoring: true,
  });
  const [isPlaying, setIsPlaying] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadTraces = useCallback(
    async (targetId?: string) => {
      setLoading(true);
      setError(null);
      try {
        const list = await apiClient.listRoutes({ page_size: 40 });
        setRoutes(list.items);
        const pick = targetId || selectedId || list.items[0]?.request_id || "";
        setSelectedId(pick);
        if (pick) {
          const full = await apiClient.getRouteDetail(pick);
          setDetail(full);
          setActiveIdx(0);
        } else {
          setDetail(null);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load routing trace.");
      } finally {
        setLoading(false);
      }
    },
    [selectedId]
  );

  useEffect(() => {
    void loadTraces(initialRequestId ?? undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialRequestId]);

  const stages = detail ? buildStages(detail) : [];

  useEffect(() => {
    if (!isPlaying || stages.length === 0) return;
    const timer = window.setInterval(() => {
      setActiveIdx((prev) => {
        if (prev >= stages.length - 1) {
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 850);
    return () => window.clearInterval(timer);
  }, [isPlaying, stages.length]);

  async function handleSelectRequest(reqId: string) {
    setSelectedId(reqId);
    setIsPlaying(false);
    if (!reqId) return;
    setLoading(true);
    setError(null);
    try {
      const full = await apiClient.getRouteDetail(reqId);
      setDetail(full);
      setActiveIdx(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load trace details.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Routing Trace Explorer</h1>
          <p className="text-xs text-slate-400">
            Visual step-by-step replay timeline from Query &rarr; Features &rarr; Classification &rarr; Router Scoring &rarr; Selected Tier &rarr; Fallback &rarr; Result
          </p>
        </div>
        <select
          aria-label="Select routing request"
          value={selectedId}
          onChange={(e) => void handleSelectRequest(e.target.value)}
          className="min-w-[270px] rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
        >
          <option value="">Select a routed request...</option>
          {routes.map((r) => (
            <option key={r.request_id} value={r.request_id}>
              [{r.selected_tier}] {r.query.slice(0, 42)} ({r.request_id.slice(0, 8)})
            </option>
          ))}
        </select>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadTraces(selectedId)} />}
      {loading ? (
        <LoadingSkeleton rows={6} />
      ) : !detail ? (
        <EmptyState
          title="No routing traces found"
          description="Submit a query in Routing Playground to inspect a visual replay timeline."
        />
      ) : (
        <div className="space-y-5">
          {/* Replay Header Controls */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-semibold text-indigo-300">
                  {detail.request_id}
                </span>
                <StatusBadge value={detail.status} />
                <StatusBadge value={detail.selected_tier} />
              </div>
              <div className="text-xs text-slate-300">
                Strategy: <span className="font-mono">{detail.router_strategy}</span> · Cost
                Savings: <span className="font-mono text-emerald-300">${detail.cost_savings.toFixed(6)}</span> ·
                Latency: <span className="font-mono">{detail.latency.toFixed(1)} ms</span>
              </div>
            </div>

            <div className="flex items-center gap-1.5" role="group" aria-label="Routing replay controls">
              <button
                type="button"
                title="Reset replay"
                onClick={() => {
                  setIsPlaying(false);
                  setActiveIdx(0);
                }}
                className="rounded-lg border border-slate-700 bg-slate-950 p-2 text-slate-200 hover:bg-slate-800"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                title="Previous stage"
                disabled={activeIdx <= 0}
                onClick={() => {
                  setIsPlaying(false);
                  setActiveIdx((i) => Math.max(0, i - 1));
                }}
                className="rounded-lg border border-slate-700 bg-slate-950 p-2 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
              >
                <SkipBack className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setIsPlaying((p) => !p)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
              >
                {isPlaying ? (
                  <>
                    <Pause className="h-3.5 w-3.5" /> Pause
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" /> Play Replay
                  </>
                )}
              </button>
              <button
                type="button"
                title="Next stage"
                disabled={activeIdx >= stages.length - 1}
                onClick={() => {
                  setIsPlaying(false);
                  setActiveIdx((i) => Math.min(stages.length - 1, i + 1));
                }}
                className="rounded-lg border border-slate-700 bg-slate-950 p-2 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
              >
                <SkipForward className="h-3.5 w-3.5" />
              </button>
              <span className="ml-2 font-mono text-xs text-slate-400">
                Stage {activeIdx + 1}/{stages.length}
              </span>
            </div>
          </div>

          {/* Visual Vertical Timeline with Expandable Stage Payloads */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <ol className="relative ml-3 space-y-4 border-l-2 border-slate-700 pl-6">
              {stages.map((stage, idx) => {
                const isActive = idx === activeIdx;
                const isVisited = idx <= activeIdx;
                const isOpen = expanded[stage.id] ?? isActive;
                return (
                  <li key={stage.id} className="relative">
                    <span
                      className={`absolute -left-[33px] top-3 flex h-6 w-6 items-center justify-center rounded-full border text-xs ${
                        isActive
                          ? "border-indigo-400 bg-indigo-600 text-white shadow-lg"
                          : isVisited
                          ? "border-emerald-500/50 bg-emerald-500/20 text-emerald-300"
                          : "border-slate-700 bg-slate-900 text-slate-500"
                      }`}
                    >
                      {isVisited && !isActive ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        idx + 1
                      )}
                    </span>

                    <div
                      data-testid={`trace-stage-${stage.id}`}
                      className={`rounded-xl border transition ${
                        isActive
                          ? "border-indigo-500 bg-indigo-500/10"
                          : "border-slate-800 bg-slate-950/60"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setActiveIdx(idx);
                          setExpanded((prev) => ({ ...prev, [stage.id]: !isOpen }));
                        }}
                        className="flex w-full items-center justify-between gap-3 p-3.5 text-left"
                      >
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-slate-100">
                              {stage.title}
                            </span>
                            <StatusBadge value={stage.badge} />
                          </div>
                          <p className="text-xs text-slate-400">{stage.summary}</p>
                        </div>
                        {isOpen ? (
                          <ChevronDown className="h-4 w-4 shrink-0 text-slate-400" />
                        ) : (
                          <ChevronRight className="h-4 w-4 shrink-0 text-slate-400" />
                        )}
                      </button>

                      {isOpen && (
                        <div className="border-t border-slate-800/80 p-3.5">
                          <pre className="max-h-56 overflow-auto rounded-lg border border-slate-800 bg-slate-900 p-3 font-mono text-[11px] text-slate-200">
                            {JSON.stringify(stage.details, null, 2)}
                          </pre>
                        </div>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
          </div>
        </div>
      )}
    </div>
  );
}
