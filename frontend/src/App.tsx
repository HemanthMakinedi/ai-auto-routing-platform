import React, { useEffect, useState } from "react";
import { apiClient } from "./api/client";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { FallbacksPage } from "./pages/FallbacksPage";
import { ModelsRegistryPage } from "./pages/ModelsRegistryPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PlaygroundPage } from "./pages/PlaygroundPage";
import { RoutingAnalyticsPage } from "./pages/RoutingAnalyticsPage";
import { ShadowPage } from "./pages/ShadowPage";
import { SimulatorPage } from "./pages/SimulatorPage";
import { TraceExplorerPage } from "./pages/TraceExplorerPage";
import type { ReadinessResponse } from "./types/api";

export type NavTab =
  | "overview"
  | "playground"
  | "traces"
  | "analytics"
  | "models"
  | "experiments"
  | "simulator"
  | "shadow"
  | "fallbacks";

const NAV_ITEMS: Array<{ id: NavTab; label: string }> = [
  { id: "overview", label: "Overview Dashboard" },
  { id: "playground", label: "Routing Playground" },
  { id: "traces", label: "Routing Trace Explorer" },
  { id: "analytics", label: "Routing Analytics" },
  { id: "shadow", label: "Shadow Routing" },
  { id: "fallbacks", label: "Fallback Analytics" },
  { id: "simulator", label: "Simulator Dashboard" },
  { id: "experiments", label: "Experiment Lab" },
  { id: "models", label: "Model Registry" },
];

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<NavTab>("overview");
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    let active = true;
    apiClient
      .getReadiness()
      .then((res) => {
        if (active) setReadiness(res);
      })
      .catch(() => {
        if (active) setReadiness(null);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleOpenTrace = (requestId: string) => {
    setSelectedTraceId(requestId);
    setActiveTab("traces");
  };

  const renderPage = () => {
    switch (activeTab) {
      case "overview":
        return <OverviewPage />;
      case "playground":
        return <PlaygroundPage onOpenTrace={handleOpenTrace} />;
      case "traces":
        return <TraceExplorerPage initialRequestId={selectedTraceId} />;
      case "analytics":
        return <RoutingAnalyticsPage />;
      case "models":
        return <ModelsRegistryPage />;
      case "experiments":
        return <ExperimentsPage />;
      case "simulator":
        return <SimulatorPage />;
      case "shadow":
        return <ShadowPage />;
      case "fallbacks":
        return <FallbacksPage />;
      default:
        return <OverviewPage />;
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col lg:flex-row">
      <aside className="w-full lg:w-64 lg:shrink-0 border-b lg:border-b-0 lg:border-r border-slate-800 bg-slate-900/90 flex flex-col justify-between">
        <div>
          <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800">
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-100">
                AI Auto-Routing
              </h1>
              <p className="text-xs text-slate-400">Cost &amp; Complexity Router</p>
            </div>
            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              className="lg:hidden rounded border border-slate-700 px-2.5 py-1 text-xs font-medium text-slate-200"
            >
              Menu
            </button>
          </div>

          <nav
            aria-label="Primary Navigation"
            className={`${mobileMenuOpen ? "block" : "hidden"} lg:block p-3 space-y-1`}
          >
            {NAV_ITEMS.map((item) => {
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setActiveTab(item.id);
                    setMobileMenuOpen(false);
                  }}
                  className={`w-full flex items-center justify-between rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-indigo-600 text-white shadow-sm"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="hidden lg:block px-5 py-4 border-t border-slate-800 text-xs text-slate-400 space-y-1">
          <div className="flex items-center justify-between">
            <span>Router Readiness</span>
            <span
              className={`inline-flex items-center gap-1.5 font-semibold ${
                readiness?.status === "ready" ? "text-emerald-400" : "text-amber-400"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  readiness?.status === "ready" ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              {readiness?.status ?? "checking"}
            </span>
          </div>
          {readiness && (
            <p className="text-[11px] text-slate-500">
              {readiness.enabled_models_count} models • {readiness.tiers_available.join("/")}
            </p>
          )}
        </div>
      </aside>

      <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
        {renderPage()}
      </main>
    </div>
  );
};

export default App;
