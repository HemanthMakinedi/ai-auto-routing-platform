import { useState, type FormEvent } from "react";
import { GitBranch, Send } from "lucide-react";
import { apiClient } from "../api/client";
import { ErrorBanner } from "../components/FeedbackStates";
import { StatusBadge } from "../components/StatusBadge";
import type {
  FaultSimulationType,
  ModelTier,
  RouterStrategy,
  RoutingRequestDetail,
} from "../types/api";

interface PlaygroundPageProps {
  onOpenTrace: (requestId: string) => void;
}

const SAMPLE_PROMPTS = [
  "Translate hello to Spanish",
  "Extract vendor, invoice_id, and total into strict JSON from this receipt.",
  "Design a fault-tolerant distributed banking architecture with active replication and audit trails.",
];

export function PlaygroundPage({ onOpenTrace }: PlaygroundPageProps) {
  const [query, setQuery] = useState(SAMPLE_PROMPTS[0]);
  const [strategy, setStrategy] = useState<RouterStrategy>("hybrid");
  const [shadowRouter, setShadowRouter] = useState<string>("rule_based");
  const [expectedTier, setExpectedTier] = useState<string>("");
  const [simulateFault, setSimulateFault] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RoutingRequestDetail | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiClient.routeQuery({
        query: query.trim(),
        router_strategy: strategy,
        shadow_router: shadowRouter ? (shadowRouter as RouterStrategy) : undefined,
        enable_shadow: Boolean(shadowRouter),
        expected_tier: expectedTier ? (expectedTier as ModelTier) : undefined,
        simulate_fault: simulateFault ? (simulateFault as FaultSimulationType) : undefined,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to route query.");
    } finally {
      setSubmitting(false);
    }
  }

  const decision = result?.decisions[0];
  const artifact = result?.artifacts[0];
  const shadow = result?.shadow_decisions[0];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-100">Routing Playground</h1>
        <p className="text-xs text-slate-400">
          Test live complexity classification, model tier routing, cost savings, shadow diffs, and fallback recovery
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4"
      >
        <div className="flex flex-wrap gap-2">
          {SAMPLE_PROMPTS.map((sample) => (
            <button
              key={sample}
              type="button"
              onClick={() => setQuery(sample)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-300 hover:border-indigo-500/50 hover:text-white"
            >
              {sample.slice(0, 48)}
              {sample.length > 48 ? "…" : ""}
            </button>
          ))}
        </div>

        <div>
          <label htmlFor="pg-query" className="block text-xs font-medium text-slate-300">
            User Query
          </label>
          <textarea
            id="pg-query"
            rows={3}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            required
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="block text-xs text-slate-400">Primary Router</label>
            <select
              aria-label="Primary router strategy"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as RouterStrategy)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              <option value="hybrid">Hybrid</option>
              <option value="rule_based">RuleBased</option>
              <option value="scoring">Scoring</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Shadow Router</label>
            <select
              aria-label="Shadow router strategy"
              value={shadowRouter}
              onChange={(e) => setShadowRouter(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              <option value="">Disabled</option>
              <option value="rule_based">RuleBased</option>
              <option value="scoring">Scoring</option>
              <option value="hybrid">Hybrid</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Expected Tier (Optional Eval)</label>
            <select
              aria-label="Expected tier"
              value={expectedTier}
              onChange={(e) => setExpectedTier(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              <option value="">Auto (from classification)</option>
              <option value="small">small</option>
              <option value="medium">medium</option>
              <option value="large">large</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Fault Injection</label>
            <select
              aria-label="Fault injection"
              value={simulateFault}
              onChange={(e) => setSimulateFault(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              <option value="">None (Healthy)</option>
              <option value="timeout">Timeout</option>
              <option value="rate_limit">Rate Limit</option>
              <option value="provider_error">Provider Error</option>
              <option value="slow_response">Slow Response</option>
            </select>
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            {submitting ? "Routing..." : "Route Query"}
          </button>
        </div>
      </form>

      {error && <ErrorBanner message={error} />}

      {result && (
        <div className="space-y-5 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs text-indigo-300">{result.request_id}</span>
              <StatusBadge value={result.status} />
              {result.fallback_used && <StatusBadge value="fallback_triggered" />}
            </div>
            <button
              type="button"
              onClick={() => onOpenTrace(result.request_id)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/40 bg-indigo-500/15 px-3 py-1.5 text-xs font-medium text-indigo-200 hover:bg-indigo-500/25"
            >
              <GitBranch className="h-3.5 w-3.5" />
              Open Visual Trace Timeline
            </button>
          </div>

          <div className="grid grid-cols-2 gap-4 md:grid-cols-6 text-xs">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Complexity Score</div>
              <div className="mt-1 font-mono text-lg font-bold text-slate-100">
                {result.complexity_score.toFixed(2)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Classification</div>
              <div className="mt-1">
                <StatusBadge value={result.classification} />
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Selected Tier</div>
              <div className="mt-1">
                <StatusBadge value={result.selected_tier} />
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Selected Model</div>
              <div className="mt-1 truncate font-mono font-semibold text-slate-100">
                {result.selected_model}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Confidence</div>
              <div className="mt-1 font-mono text-lg font-bold text-emerald-300">
                {(result.confidence * 100).toFixed(0)}%
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Cost Savings</div>
              <div className="mt-1 font-mono text-sm font-bold text-amber-300">
                ${result.cost_savings.toFixed(6)}
              </div>
              <div className="text-[11px] text-slate-400">
                {(result.cost_efficiency * 100).toFixed(1)}% saved
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-1.5">
            <div className="font-semibold text-slate-200">Decision Reasoning</div>
            <p className="text-slate-300">{decision?.decision_reason ?? result.classification_reason}</p>
            <div className="text-[11px] text-slate-400">
              Classification: {result.classification_reason}
            </div>
          </div>

          {result.response_text && (
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
              <div className="font-semibold text-slate-200">Execution Response ({result.latency.toFixed(1)} ms)</div>
              <p className="mt-1 font-mono text-slate-300">{result.response_text}</p>
            </div>
          )}

          {shadow && (
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-semibold text-slate-200">Shadow Comparison:</span>{" "}
                Actual (<span className="font-mono">{shadow.actual_router}</span> &rarr;{" "}
                {String(shadow.actual_decision.tier)}) vs Shadow (
                <span className="font-mono">{shadow.shadow_router}</span> &rarr;{" "}
                {String(shadow.shadow_decision.tier)})
              </div>
              <StatusBadge value={shadow.agreement ? "agree" : "drift"} />
            </div>
          )}

          {artifact?.candidate_scores && (
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
              <div className="mb-2 font-semibold text-slate-200">Candidate Scores & Rejections</div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {Object.entries(artifact.candidate_scores).map(([name, sc]) => (
                  <div
                    key={name}
                    className="rounded border border-slate-800 bg-slate-900 p-2 font-mono text-[11px]"
                  >
                    <div className="flex justify-between text-slate-200">
                      <span>{name}</span>
                      <span className="text-indigo-300">{sc.toFixed(4)}</span>
                    </div>
                    {artifact.rejection_reasons?.[name] && (
                      <div className="mt-1 text-[10px] text-slate-400">
                        {artifact.rejection_reasons[name]}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
