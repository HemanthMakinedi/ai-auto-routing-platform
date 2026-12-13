interface StatusBadgeProps {
  value: string | null | undefined;
}

const STYLES: Record<string, string> = {
  correct: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  completed: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  enabled: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  recovered: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  small: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  simple: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  low: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  agree: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  acceptable: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  partially_recovered: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  medium: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  fallback_triggered: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  timeout: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  rate_limit: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  large: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  complex: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  high: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  incorrect: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  failed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  disabled: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  provider_error: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  drift: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  tier_drift: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  model_drift: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  hybrid: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  scoring: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  rule_based: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  retry: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  escalate_tier: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  alternative_model: "bg-sky-500/15 text-sky-300 border-sky-500/30",
};

export function StatusBadge({ value }: StatusBadgeProps) {
  const label = value ?? "—";
  const cls = STYLES[label.toLowerCase()] ?? "bg-slate-800 text-slate-300 border-slate-700";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${cls}`}
    >
      {label}
    </span>
  );
}
