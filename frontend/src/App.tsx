import {
  Satellite,
  LayoutDashboard,
  Leaf,
  Map,
  GitCompareArrows,
  FileBarChart,
  Plus,
  Menu,
  X,
  Activity,
  Download,
  Trash2,
  RefreshCw,
  LogOut,
} from "lucide-react";
import axios from "axios";

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ComponentProps,
  type FormEvent,
} from "react";

import GeoTIFFUpload from "./components/upload/GeoTIFFUpload";
import AnalysisResults from "./components/analysis/AnalysisResults";
import AuthPage from "./components/auth/AuthPage";
import NDVIMap from "./components/map/NDVIMap";
import api, { setCsrfToken } from "./services/api";

interface AuthenticatedUser {
  id: string;
  email: string;
}

type ModuleName =
  | "Overview"
  | "NDVI Analysis"
  | "Vegetation"
  | "Change Detection"
  | "Reports";
interface Bounds {
  west: number;
  south: number;
  east: number;
  north: number;
}

type AnalysisResult = NonNullable<
  ComponentProps<typeof AnalysisResults>["result"]
> & {
  preview: { bounds: Bounds };
  boundary: { width: number; height: number; crs: string } | null;
};

interface AnalysisHistoryItem {
  job_id: string;
  acquisition_date: string | null;
  processed_at: string;
  source_filename: string;
  compare_ready: boolean;
  preview_url: string;
  statistics?: {
    mean?: number;
    spatial?: {
      vegetation_coverage_percent?: number;
    };
  } | null;
  classification?: {
    vegetation_coverage_percent?: number;
    total_area_hectares?: number;
    vegetated_area_hectares?: number;
  } | null;
}

type DashboardRecentItem = Pick<
  AnalysisHistoryItem,
  "job_id" | "acquisition_date" | "processed_at" | "source_filename" | "compare_ready"
>;

interface DashboardSummary {
  total_analyses: number;
  average_ndvi: number | null;
  average_vegetation_coverage: number | null;
  comparison_ready: number;
}

interface ComparisonResult {
  comparison_id: string;
  earlier: {
    job_id: string;
    acquisition_date: string;
  };
  later: {
    job_id: string;
    acquisition_date: string;
  };
  results: {
    valid_pixels: number;
    mean_ndvi_change: number;
    change_threshold: number;
    vegetation_gain: {
      pixels: number;
      percentage: number;
    };
    vegetation_loss: {
      pixels: number;
      percentage: number;
    };
    stable: {
      pixels: number;
      percentage: number;
    };
  };
  preview: {
    url: string;
    bounds: Bounds;
    width: number;
    height: number;
  };
}

const navigation: { label: ModuleName; icon: typeof LayoutDashboard }[] = [
  { label: "Overview", icon: LayoutDashboard },
  { label: "NDVI Analysis", icon: Satellite },
  { label: "Vegetation", icon: Leaf },
  { label: "Change Detection", icon: GitCompareArrows },
  { label: "Reports", icon: FileBarChart },
];

function formatDate(value: string | null) {
  if (!value) return "Date not provided";

  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function DashboardApp({
  user,
  onLogout,
}: {
  user: AuthenticatedUser;
  onLogout: () => void;
}) {
  const [activeModule, setActiveModule] = useState<ModuleName>("Overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [analysisResult, setAnalysisResult] =
    useState<AnalysisResult | null>(null);

  const [history, setHistory] = useState<AnalysisHistoryItem[]>([]);
  const [recentAnalyses, setRecentAnalyses] =
    useState<DashboardRecentItem[]>([]);
  const [dashboardSummary, setDashboardSummary] =
    useState<DashboardSummary | null>(null);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");
  const [deletingJobId, setDeletingJobId] = useState("");
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState("");

  const [earlierJobId, setEarlierJobId] = useState("");
  const [laterJobId, setLaterJobId] = useState("");

  const [comparisonResult, setComparisonResult] =
    useState<ComparisonResult | null>(null);
  const [comparisonLoading, setComparisonLoading] = useState(false);
  const [comparisonError, setComparisonError] = useState("");

  const baseUrl = import.meta.env.VITE_API_BASE_URL ?? "";

  const loadHistory = useCallback(async () => {
    try {
      const [historyResponse, summaryResponse, recentResponse] =
        await Promise.all([
          api.get<{ analyses: AnalysisHistoryItem[] }>("/api/analysis/history"),
          api.get<DashboardSummary>("/api/dashboard/summary"),
          api.get<{ analyses: DashboardRecentItem[] }>("/api/dashboard/recent"),
        ]);
      const analyses = Array.isArray(historyResponse.data.analyses)
        ? historyResponse.data.analyses
        : [];
      setHistory(analyses);
      setHistoryError("");
      setDashboardSummary(summaryResponse.data);
      setRecentAnalyses(
        Array.isArray(recentResponse.data.analyses)
          ? recentResponse.data.analyses
          : []
      );

      // Preselect the two most recent dated analyses when no selection exists.
      const datedAnalyses = analyses
        .filter((item) => item.compare_ready && item.acquisition_date)
        .sort((a, b) =>
          (a.acquisition_date ?? "").localeCompare(b.acquisition_date ?? "")
        );

      if (datedAnalyses.length >= 2) {
        setEarlierJobId((current) => current || datedAnalyses[datedAnalyses.length - 2].job_id);
        setLaterJobId((current) => current || datedAnalyses[datedAnalyses.length - 1].job_id);
      }
    } catch {
      setHistoryError("Could not load dashboard data. Please try again.");
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  const refreshHistory = () => {
    setHistoryLoading(true);
    setHistoryError("");
    void loadHistory();
  };

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void loadHistory();
    });
    return () => {
      active = false;
    };
  }, [loadHistory]);

  const handleAnalysisComplete = (result: AnalysisResult) => {
    setAnalysisResult(result);
    setAnalysisError("");
    setActiveModule("NDVI Analysis");
    void loadHistory();
  };

  const handleOpenAnalysis = async (jobId: string) => {
    setActiveModule("NDVI Analysis");
    setAnalysisLoading(true);
    setAnalysisError("");
    try {
      const response = await api.get<AnalysisResult & {
        status: string;
        error?: string | null;
      }>(`/api/analysis/${jobId}`);
      if (response.data.status !== "completed") {
        throw new Error(
          response.data.error || "This analysis is not ready to view yet."
        );
      }
      setAnalysisResult(response.data);
    } catch (error) {
      setAnalysisError(
        error instanceof Error ? error.message : "Could not open this analysis."
      );
    } finally {
      setAnalysisLoading(false);
    }
  };

  const handleDeleteAnalysis = async (jobId: string) => {
    if (!window.confirm("Delete this analysis and its stored results?")) return;
    setDeletingJobId(jobId);
    try {
      await api.delete(`/api/analysis/${jobId}`);
      if (analysisResult?.job_id === jobId) setAnalysisResult(null);
      setHistoryLoading(true);
      await loadHistory();
    } catch {
      setHistoryError("Could not delete the analysis. Please try again.");
    } finally {
      setDeletingJobId("");
    }
  };

  const comparableAnalyses = useMemo(
    () =>
      history
        .filter((item) => item.compare_ready && item.acquisition_date)
        .sort((a, b) =>
          (a.acquisition_date ?? "").localeCompare(b.acquisition_date ?? "")
        ),
    [history]
  );

  const earlierAnalysis = comparableAnalyses.find(
    (item) => item.job_id === earlierJobId
  );
  const laterAnalysis = comparableAnalyses.find(
    (item) => item.job_id === laterJobId
  );

  const selectionIsValid =
    !!earlierAnalysis &&
    !!laterAnalysis &&
    earlierAnalysis.job_id !== laterAnalysis.job_id &&
    !!earlierAnalysis.acquisition_date &&
    !!laterAnalysis.acquisition_date &&
    earlierAnalysis.acquisition_date < laterAnalysis.acquisition_date;

  const handleCompare = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectionIsValid) {
      setComparisonError(
        "Select two different analyses, with the earlier acquisition date first."
      );
      return;
    }

    setComparisonLoading(true);
    setComparisonError("");
    setComparisonResult(null);

    try {
      const formData = new FormData();
      formData.append("earlier_job_id", earlierJobId);
      formData.append("later_job_id", laterJobId);

      const response = await api.post<ComparisonResult>(
        "/api/analysis/compare",
        formData,
      );
      setComparisonResult(response.data);
    } catch (error) {
      const detail = axios.isAxiosError(error)
        ? error.response?.data?.detail
        : null;
      setComparisonError(
        typeof detail === "string"
          ? detail
          : error instanceof Error
            ? error.message
            : "Something went wrong",
      );
    } finally {
      setComparisonLoading(false);
    }
  };

  const metrics = [
    {
      label: "Total Analyses",
      value: dashboardSummary?.total_analyses.toLocaleString("en-IN") ?? "—",
      icon: Activity,
      detail: "Completed analyses",
    },
    {
      label: "Comparison Ready",
      value: dashboardSummary?.comparison_ready.toLocaleString("en-IN") ?? "—",
      icon: GitCompareArrows,
      detail: "Analyses with acquisition dates",
    },
    {
      label: "Average NDVI",
      value: dashboardSummary?.average_ndvi?.toFixed(3) ?? "—",
      icon: Leaf,
      detail: "Across saved analyses",
    },
    {
      label: "Vegetation Coverage",
      value:
        dashboardSummary?.average_vegetation_coverage != null
          ? `${dashboardSummary.average_vegetation_coverage.toFixed(1)}%`
          : "—",
      icon: Map,
      detail: "Average across saved analyses",
    },
  ];

  const pageDescriptions: Record<ModuleName, string> = {
    Overview: "Your analysis activity and latest vegetation insights.",
    "NDVI Analysis": "Process satellite imagery and inspect vegetation metrics.",
    Vegetation: "Review green-cover statistics across completed analyses.",
    "Change Detection": "Compare vegetation between satellite acquisitions.",
    Reports: "Download analysis summaries and processed raster outputs.",
  };

  return (
    <div className="app-shell flex min-h-screen">
      {sidebarOpen && (
        <button
          type="button"
          className="fixed inset-0 z-30 bg-black/70 backdrop-blur-sm md:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-label="Close navigation"
        />
      )}

      <aside
        id="primary-navigation"
        className={`app-sidebar fixed inset-y-0 left-0 z-40 flex h-screen w-64 shrink-0 flex-col border-r p-5 transition-transform duration-300 md:sticky md:top-0 md:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        }`}
      >
        <div className="mb-10 flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            <div className="brand-mark grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-emerald-400/10">
              <Satellite className="text-emerald-300" size={22} />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold tracking-tight text-white">
                NDVIxplorer
              </h1>
              <p className="mt-1 text-[9px] font-semibold tracking-[0.16em] text-emerald-100/45">
                GREEN INTELLIGENCE
              </p>
            </div>
          </div>
          <button
            type="button"
            className="icon-button grid place-items-center md:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <p className="mb-3 px-3 text-[10px] font-semibold tracking-[0.18em] text-slate-500">
          WORKSPACE
        </p>

        <nav aria-label="Main navigation" className="space-y-1.5">
          {navigation.map((item) => {
            const Icon = item.icon;

            return (
              <button
                key={item.label}
                type="button"
                onClick={() => {
                  setActiveModule(item.label);
                  setSidebarOpen(false);
                }}
                aria-current={activeModule === item.label ? "page" : undefined}
                className={`module-nav-button flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left text-sm ${
                  activeModule === item.label
                    ? "bg-emerald-500/10 text-emerald-200"
                    : ""
                }`}
              >
                <Icon size={18} strokeWidth={1.8} />
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="mt-auto border-t border-white/10 pt-5">
          <div className="flex items-center gap-3 rounded-xl bg-white/[0.03] p-3">
            <span className="relative flex h-2.5 w-2.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-30" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" />
            </span>
            <div>
              <p className="text-xs font-medium text-slate-300">Workspace ready</p>
              <p className="mt-0.5 text-[10px] text-slate-500">NDVIxplorer · v2.0</p>
            </div>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <main className="min-w-0 flex-1 px-4 pb-8 pt-4 sm:px-6 sm:pb-10 sm:pt-6 lg:px-10 lg:pt-9">
        {/* Header */}
        <header className="mb-7 flex items-center justify-between gap-3 sm:mb-9">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              className="icon-button grid shrink-0 place-items-center md:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
              aria-controls="primary-navigation"
              aria-expanded={sidebarOpen}
            >
              <Menu size={19} />
            </button>
            <div className="min-w-0">
              <p className="mb-1.5 hidden text-[10px] font-semibold tracking-[0.18em] text-emerald-200/55 sm:block">
                WORKSPACE <span className="mx-1 text-slate-700">/</span>{" "}
                {activeModule.toUpperCase()}
              </p>
              <h2 className="truncate text-xl font-semibold tracking-tight text-white sm:text-2xl">
                {activeModule === "Overview" ? "Geospatial Overview" : activeModule}
              </h2>
              <p className="mt-1 hidden text-sm text-slate-400 sm:block">
                {pageDescriptions[activeModule]}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <span className="hidden max-w-40 truncate text-xs text-slate-400 xl:block">
              {user.email}
            </span>
            <button
              type="button"
              onClick={onLogout}
              aria-label="Sign out"
              title="Sign out"
              className="icon-button grid place-items-center"
            >
              <LogOut size={17} />
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveModule("NDVI Analysis");
                setSidebarOpen(false);
              }}
              aria-label="Start a new analysis"
              className="btn-primary inline-flex shrink-0 items-center gap-2 px-3 py-2.5 text-sm font-semibold sm:px-4"
            >
              <Plus size={17} />
              <span className="hidden sm:inline">New analysis</span>
            </button>
          </div>
        </header>

        {/* Welcome section */}
        {activeModule === "Overview" && (
          <section className="overview-hero mb-7 p-5 sm:mb-8 sm:p-8">
            <div className="relative z-10 max-w-2xl">
              <p className="mb-3 inline-flex items-center gap-2 rounded-full border border-emerald-200/15 bg-emerald-200/[0.06] px-3 py-1.5 text-[10px] font-semibold tracking-[0.16em] text-emerald-100/80">
                <Leaf size={13} />
                SATELLITE-POWERED INSIGHTS
              </p>
              <h3 className="max-w-xl text-2xl font-semibold leading-tight tracking-tight text-white sm:text-3xl">
                A clearer view of urban green cover.
              </h3>
              <p className="mt-3 max-w-xl text-sm leading-6 text-emerald-50/65 sm:text-base">
                Turn multispectral imagery into meaningful vegetation metrics,
                maps, and change insights.
              </p>
              <div className="mt-6 flex flex-wrap gap-2.5">
                <button
                  type="button"
                  onClick={() => setActiveModule("Change Detection")}
                  className="btn-secondary inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium"
                >
                  <GitCompareArrows size={16} />
                  Compare analyses
                </button>
                <button
                  type="button"
                  onClick={() => setActiveModule("Reports")}
                  className="btn-secondary inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium"
                >
                  <FileBarChart size={16} />
                  View reports
                </button>
              </div>
            </div>
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -right-16 -top-28 hidden h-80 w-80 rounded-full border border-emerald-100/10 lg:block"
            >
              <div className="absolute inset-8 rounded-full border border-emerald-100/10" />
              <div className="absolute inset-16 rounded-full border border-emerald-100/10" />
              <div className="absolute right-16 top-24 h-3 w-3 rounded-full bg-emerald-200 shadow-[0_0_30px_8px_rgba(110,231,164,0.28)]" />
            </div>
          </section>
        )}

        {/* Metrics */}
        {activeModule === "Overview" && (
        <section className="mb-8 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {metrics.map((metric) => {
            const Icon = metric.icon;

            return (
              <div
                key={metric.label}
                className="metric-card p-5"
              >
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm font-medium text-slate-300">{metric.label}</p>
                  <span className="metric-icon shrink-0">
                    <Icon size={18} strokeWidth={1.8} />
                  </span>
                </div>
                <h3 className="mt-5 text-3xl font-semibold tracking-tight text-white">
                  {metric.value}
                </h3>
                <p className="mt-2 text-xs text-slate-500">{metric.detail}</p>
              </div>
            );
          })}
        </section>
        )}

        {/* Upload and analysis results */}
        {activeModule === "NDVI Analysis" && (
          <>
            <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
              <GeoTIFFUpload onAnalysisComplete={handleAnalysisComplete} />
              <div>
                {analysisError && (
                  <p role="alert" className="alert-error mb-4 text-sm">
                    {analysisError}
                  </p>
                )}
                {analysisLoading ? (
                  <div className="ui-panel p-8 text-center text-sm text-slate-400">
                    Loading saved analysis…
                  </div>
                ) : (
                  <AnalysisResults result={analysisResult} />
                )}
              </div>
            </div>
            {history.length > 0 && (
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <label
                  htmlFor="saved-analysis"
                  className="text-sm text-slate-400"
                >
                  Open a saved analysis
                </label>
                <select
                  id="saved-analysis"
                  defaultValue=""
                  onChange={(event) => {
                    if (event.target.value) {
                      void handleOpenAnalysis(event.target.value);
                      event.target.value = "";
                    }
                  }}
                  className="ui-input max-w-full px-3 py-2 text-sm sm:min-w-[280px]"
                >
                  <option value="">Select an analysis</option>
                  {history.map((item) => (
                    <option key={item.job_id} value={item.job_id}>
                      {item.source_filename} · {formatDate(item.acquisition_date)}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </>
        )}

        {/* Spatial NDVI visualization */}
        {activeModule === "NDVI Analysis" && analysisResult && (
          <section className="mt-8 space-y-4">
            <div>
              <p className="text-[10px] font-semibold tracking-[0.16em] text-emerald-200/60">
                MAP EXPLORER
              </p>
              <h2 className="mt-1 text-lg font-semibold text-white">
                Spatial NDVI visualization
              </h2>
            </div>
            <NDVIMap
              jobId={analysisResult.job_id}
              bounds={analysisResult.preview.bounds}
              hasBoundary={Boolean(analysisResult.boundary)}
            />
          </section>
        )}

        {/* Temporal Change Detection */}
        {activeModule === "Change Detection" && (
        <section className="mt-2 space-y-6">
          <div>
            <p className="text-[10px] font-semibold tracking-[0.16em] text-emerald-200/60">
              MULTI-TEMPORAL ANALYSIS
            </p>
            <h2 className="mt-1 text-xl font-semibold text-white">
              Detect change over time
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Compare vegetation changes between two satellite acquisitions.
            </p>
          </div>

          <form
            onSubmit={handleCompare}
            className="ui-panel grid grid-cols-1 gap-4 p-5 sm:grid-cols-2 sm:p-6"
          >
            <div>
              <label
                htmlFor="earlier-analysis"
                className="block text-sm text-slate-400 mb-2"
              >
                Earlier acquisition
              </label>
              <select
                id="earlier-analysis"
                required
                value={earlierJobId}
                onChange={(event) => {
                  setEarlierJobId(event.target.value);
                  setComparisonResult(null);
                  setComparisonError("");
                }}
                className="ui-input px-3 py-3 text-sm"
              >
                <option value="">Select earlier analysis</option>
                {comparableAnalyses.map((analysis) => (
                  <option key={analysis.job_id} value={analysis.job_id}>
                    {formatDate(analysis.acquisition_date)} — {analysis.source_filename}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="later-analysis"
                className="block text-sm text-slate-400 mb-2"
              >
                Later acquisition
              </label>
              <select
                id="later-analysis"
                required
                value={laterJobId}
                onChange={(event) => {
                  setLaterJobId(event.target.value);
                  setComparisonResult(null);
                  setComparisonError("");
                }}
                className="ui-input px-3 py-3 text-sm"
              >
                <option value="">Select later analysis</option>
                {comparableAnalyses.map((analysis) => (
                  <option key={analysis.job_id} value={analysis.job_id}>
                    {formatDate(analysis.acquisition_date)} — {analysis.source_filename}
                  </option>
                ))}
              </select>
            </div>

            {comparableAnalyses.length < 2 && (
              <p className="alert-warning sm:col-span-2 text-sm">
                At least two processed analyses with acquisition dates are
                required for temporal comparison.
              </p>
            )}

            {earlierJobId && laterJobId && !selectionIsValid && (
              <p className="alert-warning sm:col-span-2 text-sm">
                Choose two different analyses and place the older acquisition
                first.
              </p>
            )}

            <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
              <button
                type="submit"
                disabled={comparisonLoading || !selectionIsValid}
                className="btn-primary inline-flex items-center gap-2 px-4 py-3 text-sm font-semibold disabled:opacity-50"
              >
                {comparisonLoading ? "Comparing imagery..." : "Compare analyses"}
              </button>
              <button
                type="button"
                onClick={refreshHistory}
                disabled={historyLoading}
                className="btn-secondary inline-flex items-center gap-2 px-4 py-3 text-sm disabled:opacity-50"
              >
                <RefreshCw
                  size={15}
                  className={historyLoading ? "animate-spin" : ""}
                />
                {historyLoading ? "Refreshing..." : "Refresh history"}
              </button>
            </div>

            {historyError && (
              <p role="alert" className="alert-error sm:col-span-2 text-sm">
                {historyError}
              </p>
            )}
            {comparisonError && (
              <p role="alert" className="alert-error sm:col-span-2 text-sm">
                {comparisonError}
              </p>
            )}
          </form>

          {/* Comparison results */}
          {comparisonResult && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center gap-2 text-sm text-slate-400">
                <span>
                  Earlier: {formatDate(comparisonResult.earlier.acquisition_date)}
                </span>
                <span>→</span>
                <span>
                  Later: {formatDate(comparisonResult.later.acquisition_date)}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <div className="metric-card p-5">
                  <p className="text-sm text-slate-400">Mean NDVI change</p>
                  <h3 className="text-3xl font-semibold mt-3 text-white">
                    {comparisonResult.results.mean_ndvi_change.toFixed(3)}
                  </h3>
                </div>

                <div className="metric-card p-5">
                  <p className="text-sm text-slate-400">Vegetation gain</p>
                  <h3 className="text-3xl font-semibold mt-3 text-emerald-400">
                    {comparisonResult.results.vegetation_gain.percentage.toFixed(2)}%
                  </h3>
                  <p className="text-xs text-slate-500 mt-2">
                    {comparisonResult.results.vegetation_gain.pixels.toLocaleString()} pixels
                  </p>
                </div>

                <div className="metric-card p-5">
                  <p className="text-sm text-slate-400">Vegetation loss</p>
                  <h3 className="text-3xl font-semibold mt-3 text-red-400">
                    {comparisonResult.results.vegetation_loss.percentage.toFixed(2)}%
                  </h3>
                  <p className="text-xs text-slate-500 mt-2">
                    {comparisonResult.results.vegetation_loss.pixels.toLocaleString()} pixels
                  </p>
                </div>

                <div className="metric-card p-5">
                  <p className="text-sm text-slate-400">Stable</p>
                  <h3 className="text-3xl font-semibold mt-3 text-slate-200">
                    {comparisonResult.results.stable.percentage.toFixed(2)}%
                  </h3>
                  <p className="text-xs text-slate-500 mt-2">
                    {comparisonResult.results.stable.pixels.toLocaleString()} pixels
                  </p>
                </div>
              </div>

              <div className="space-y-4">
                <h3 className="text-lg font-semibold text-white">
                  Vegetation change map
                </h3>
                <NDVIMap
                  jobId={comparisonResult.earlier.job_id}
                  bounds={comparisonResult.preview.bounds}
                  comparisonId={comparisonResult.comparison_id}
                  comparisonBounds={comparisonResult.preview.bounds}
                />
              </div>

              <p className="text-xs text-slate-500">
                Change threshold: ±{comparisonResult.results.change_threshold}.
                Statistics are calculated over valid overlapping pixels.
              </p>
            </div>
          )}
        </section>
        )}

        {activeModule === "Vegetation" && (
          <section className="ui-panel p-5 sm:p-6">
            <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-semibold">Vegetation coverage by analysis</h3>
                <p className="mt-1 text-sm text-slate-500">
                  Coverage uses the saved classified pixels for each analysis.
                </p>
              </div>
              <button
                type="button"
                onClick={refreshHistory}
                disabled={historyLoading}
                className="text-sm text-emerald-400 hover:text-emerald-300 disabled:opacity-50"
              >
                {historyLoading ? "Refreshing…" : "Refresh"}
              </button>
            </div>
            {historyError && (
              <p role="alert" className="alert-error mb-4 text-sm">
                {historyError}
              </p>
            )}
            {historyLoading ? (
              <p className="py-8 text-center text-sm text-slate-500">
                Loading vegetation analyses…
              </p>
            ) : history.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">
                Complete an analysis to see vegetation statistics here.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-white/5">
                <table className="data-table w-full min-w-[680px] text-left text-sm">
                  <thead className="text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="pb-3 pr-4 font-medium">Analysis</th>
                      <th className="pb-3 pr-4 font-medium">Acquired</th>
                      <th className="pb-3 pr-4 font-medium">Mean NDVI</th>
                      <th className="pb-3 pr-4 font-medium">Green cover</th>
                      <th className="pb-3 font-medium">Vegetated area</th>
                      <th className="pb-3 pl-3 font-medium">Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.map((analysis) => {
                      const coverage =
                        analysis.statistics?.spatial
                          ?.vegetation_coverage_percent ??
                        analysis.classification?.vegetation_coverage_percent;
                      const area =
                        analysis.classification?.vegetated_area_hectares;
                      const mean = analysis.statistics?.mean;
                      return (
                        <tr key={analysis.job_id} className="text-slate-300">
                          <td className="max-w-[280px] truncate py-4 pr-4">
                            {analysis.source_filename}
                          </td>
                          <td className="py-4 pr-4">
                            {formatDate(analysis.acquisition_date)}
                          </td>
                          <td className="py-4 pr-4">
                            {mean == null ? "—" : mean.toFixed(3)}
                          </td>
                          <td className="py-4 pr-4">
                            {coverage == null ? "—" : `${coverage.toFixed(1)}%`}
                          </td>
                          <td className="py-4">
                            {area == null
                              ? "—"
                              : `${area.toLocaleString("en-US", {
                                  maximumFractionDigits: 2,
                                })} ha`}
                          </td>
                          <td className="py-4 pl-3">
                            <button
                              type="button"
                              onClick={() => void handleOpenAnalysis(analysis.job_id)}
                              className="font-medium text-emerald-200 transition-colors hover:text-white"
                            >
                              Open
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {activeModule === "Reports" && (
          <section className="ui-panel p-5 sm:p-6">
            <div className="mb-6">
              <h3 className="font-semibold">Analysis reports</h3>
              <p className="mt-1 text-sm text-slate-500">
                Reports include the saved statistics only. Source imagery and
                server storage details are not included.
              </p>
            </div>
            {historyError && (
              <p role="alert" className="alert-error mb-4 text-sm">
                {historyError}
              </p>
            )}
            {historyLoading ? (
              <p className="py-8 text-center text-sm text-slate-500">
                Loading saved analyses…
              </p>
            ) : history.length === 0 ? (
              <div className="py-8 text-center">
                <p className="text-sm text-slate-400">No reports available yet.</p>
                <button
                  type="button"
                  onClick={() => setActiveModule("NDVI Analysis")}
                  className="mt-3 text-sm text-emerald-400 hover:text-emerald-300"
                >
                  Start an analysis
                </button>
              </div>
            ) : (
              <ul className="divide-y divide-white/10">
                {history.map((analysis) => (
                  <li
                    key={analysis.job_id}
                    className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-200">
                        {analysis.source_filename}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        Acquired {formatDate(analysis.acquisition_date)}
                      </p>
                    </div>
                    <div className="flex w-full items-center gap-2 sm:w-auto sm:shrink-0">
                      <a
                        href={`${baseUrl}/api/analysis/${analysis.job_id}/report`}
                        className="btn-secondary inline-flex min-h-10 flex-1 items-center justify-center gap-2 px-3 py-2 text-sm sm:flex-none"
                      >
                        <Download size={15} />
                        Download CSV
                      </a>
                      <button
                        type="button"
                        onClick={() => void handleDeleteAnalysis(analysis.job_id)}
                        disabled={deletingJobId === analysis.job_id}
                        aria-label={`Delete ${analysis.source_filename}`}
                        className="inline-flex min-h-10 flex-1 items-center justify-center gap-2 rounded-xl border border-rose-300/15 bg-rose-400/[0.04] px-3 py-2 text-sm text-rose-200 transition hover:border-rose-300/35 hover:bg-rose-400/[0.08] disabled:opacity-50 sm:flex-none"
                      >
                        <Trash2 size={15} />
                        {deletingJobId === analysis.job_id ? "Deleting…" : "Delete"}
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {/* Recent analyses */}
        {activeModule === "Overview" && (
        <section className="ui-panel mt-8 p-5 sm:p-6">
          <div className="flex flex-wrap justify-between items-center gap-3 mb-6">
            <h3 className="font-semibold">Recent analyses</h3>
            <button
              type="button"
              onClick={refreshHistory}
              className="btn-secondary inline-flex items-center gap-2 px-3 py-2 text-xs"
            >
              <RefreshCw
                size={14}
                className={historyLoading ? "animate-spin" : ""}
              />
              {historyLoading ? "Refreshing" : "Refresh"}
            </button>
          </div>

          {historyLoading ? (
            <p className="py-8 text-center text-sm text-slate-400">
              Loading analysis history...
            </p>
          ) : recentAnalyses.length === 0 ? (
            <div className="text-center py-12">
              <Satellite size={30} className="mx-auto text-slate-600 mb-3" />
              <p className="text-sm text-slate-400">No analyses yet</p>
              <p className="text-xs text-slate-600 mt-2">
                Your processed satellite imagery will appear here.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {recentAnalyses.map((analysis) => (
                <div
                  key={analysis.job_id}
                  className="analysis-row flex flex-wrap items-center justify-between gap-3 p-4"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-200 truncate">
                      {analysis.source_filename || "Uploaded raster"}
                    </p>
                    <p className="text-xs text-slate-500 mt-1">
                      Acquisition: {formatDate(analysis.acquisition_date)}
                    </p>
                  </div>
                  <span
                    className={`rounded-full border px-2.5 py-1 text-xs font-medium ${
                      analysis.compare_ready
                        ? "border-emerald-300/15 bg-emerald-300/[0.07] text-emerald-200"
                        : "border-amber-300/15 bg-amber-300/[0.06] text-amber-200"
                    }`}
                  >
                    {analysis.compare_ready ? "Comparison ready" : "Date required"}
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleOpenAnalysis(analysis.job_id)}
                    className="btn-secondary px-3 py-2 text-sm"
                  >
                    Open
                  </button>
                </div>
              ))}
            </div>
          )}
          {historyError && (
            <p role="alert" className="alert-error mt-4 text-sm">
              {historyError}
            </p>
          )}
        </section>
        )}
      </main>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState<AuthenticatedUser | null>(null);
  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [sessionError, setSessionError] = useState("");

  useEffect(() => {
    let active = true;
    api.get<{
      user: AuthenticatedUser;
      csrf_token: string;
    }>("/api/auth/me")
      .then(({ data }) => {
        if (!active) return;
        setCsrfToken(data.csrf_token);
        setUser(data.user);
      })
      .catch((error: unknown) => {
        if (!active) return;
        setCsrfToken(null);
        setUser(null);
        if (
          axios.isAxiosError(error) &&
          error.response?.status !== 401
        ) {
          setSessionError(
            "Could not connect to the account service. Check the API and database, then try again.",
          );
        }
      })
      .finally(() => {
        if (active) setIsCheckingSession(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const handleExpiredSession = () => {
      setCsrfToken(null);
      setUser(null);
      setSessionError("Your session expired. Please sign in again.");
    };
    window.addEventListener("auth:expired", handleExpiredSession);
    return () => window.removeEventListener("auth:expired", handleExpiredSession);
  }, []);

  const handleAuthenticated = (authenticatedUser: AuthenticatedUser) => {
    setSessionError("");
    setUser(authenticatedUser);
  };

  const handleLogout = async () => {
    try {
      await api.post("/api/auth/logout");
      setSessionError("");
    } catch {
      setSessionError("Could not confirm sign out. Please try again.");
    } finally {
      setCsrfToken(null);
      setUser(null);
    }
  };

  if (isCheckingSession) {
    return (
      <main className="flex min-h-screen items-center justify-center px-4">
        <div className="ui-panel flex items-center gap-3 px-5 py-4 text-sm text-slate-300">
          <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-300" />
          Checking your session...
        </div>
      </main>
    );
  }

  if (!user) {
    return (
      <AuthPage
        initialError={sessionError}
        onAuthenticated={handleAuthenticated}
      />
    );
  }

  return <DashboardApp user={user} onLogout={() => void handleLogout()} />;
}
