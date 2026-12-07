import {
  Satellite,
  LayoutDashboard,
  Leaf,
  Map,
  GitCompareArrows,
  FileBarChart,
  Plus,
  ArrowUpRight,
  Activity,
  Download,
  Trash2,
} from "lucide-react";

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
import NDVIMap from "./components/map/NDVIMap";
import api from "./services/api";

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

function App() {
  const [activeModule, setActiveModule] = useState<ModuleName>("Overview");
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

      const response = await fetch(`${baseUrl}/api/analysis/compare`, {
        method: "POST",
        body: formData,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Temporal comparison failed");
      }

      setComparisonResult(data);
    } catch (error) {
      setComparisonError(
        error instanceof Error ? error.message : "Something went wrong"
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
    <div className="min-h-screen bg-[#090e17] text-slate-200 flex">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-slate-800/80 p-6 flex flex-col">
        <div className="flex items-center gap-3 mb-12">
          <div className="w-10 h-10 rounded-xl bg-emerald-500/10 flex items-center justify-center">
            <Satellite className="text-emerald-400" size={23} />
          </div>
          <div>
            <h1 className="font-semibold text-lg tracking-tight">NDVIxplorer</h1>
            <p className="text-[11px] text-slate-500">GEOSPATIAL INTELLIGENCE</p>
          </div>
        </div>

        <p className="text-[10px] font-semibold tracking-[0.15em] text-slate-500 mb-4">
          WORKSPACE
        </p>

        <nav className="space-y-1">
          {navigation.map((item) => {
            const Icon = item.icon;

            return (
              <button
                key={item.label}
                type="button"
                onClick={() => setActiveModule(item.label)}
                aria-current={activeModule === item.label ? "page" : undefined}
                className={`w-full flex items-center gap-3 px-3 py-3 rounded-lg text-sm transition-colors ${
                  activeModule === item.label
                    ? "bg-emerald-500/10 text-emerald-400"
                    : "text-slate-400 hover:bg-slate-800/70 hover:text-white"
                }`}
              >
                <Icon size={18} />
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="mt-auto border-t border-slate-800 pt-5">
          <p className="text-xs text-slate-600 mt-6">NDVIxplorer v2.0</p>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 min-w-0 p-6 lg:p-10">
        {/* Header */}
        <header className="flex justify-between items-center mb-10">
          <div>
            <p className="text-xs text-slate-500 mb-2">
              WORKSPACE / {activeModule.toUpperCase()}
            </p>
            <h2 className="text-2xl font-semibold tracking-tight">
              {activeModule === "Overview" ? "Geospatial Overview" : activeModule}
            </h2>
            <p className="text-sm text-slate-500 mt-1">
              {pageDescriptions[activeModule]}
            </p>
          </div>

          <button
            type="button"
            onClick={() => setActiveModule("NDVI Analysis")}
            className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-medium text-sm px-4 py-2.5 rounded-lg transition-colors"
          >
            <Plus size={17} />
            New analysis
          </button>
        </header>

        {/* Welcome section */}
        {activeModule === "Overview" && (
        <section className="flex flex-wrap justify-between items-center gap-4 mb-8">
          <div>
            <h3 className="text-lg font-medium">Your workspace</h3>
            <p className="text-sm text-slate-500 mt-1">
              Start exploring satellite imagery and vegetation data.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setActiveModule("NDVI Analysis")}
              className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-medium text-sm px-4 py-2.5 rounded-lg transition-colors"
            >
              <Plus size={17} />
              New analysis
            </button>
            <button
              type="button"
              onClick={() => setActiveModule("Change Detection")}
              className="rounded-lg border border-slate-700 px-4 py-2.5 text-sm text-slate-200 transition-colors hover:border-emerald-500"
            >
              Compare analyses
            </button>
            <button
              type="button"
              onClick={() => setActiveModule("Reports")}
              className="rounded-lg border border-slate-700 px-4 py-2.5 text-sm text-slate-200 transition-colors hover:border-emerald-500"
            >
              View reports
            </button>
          </div>
        </section>
        )}

        {/* Metrics */}
        {activeModule === "Overview" && (
        <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-8">
          {metrics.map((metric) => {
            const Icon = metric.icon;

            return (
              <div
                key={metric.label}
                className="bg-[#111927] border border-slate-800 rounded-xl p-5"
              >
                <div className="flex justify-between items-center">
                  <p className="text-sm text-slate-400">{metric.label}</p>
                  <Icon size={18} className="text-emerald-400" />
                </div>
                <h3 className="text-3xl font-semibold mt-5">{metric.value}</h3>
                <p className="text-xs text-slate-600 mt-2">{metric.detail}</p>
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
                  <p role="alert" className="mb-4 text-sm text-red-400">
                    {analysisError}
                  </p>
                )}
                {analysisLoading ? (
                  <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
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
                  className="max-w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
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
            <h2 className="text-lg font-semibold text-white">
              Spatial NDVI visualization
            </h2>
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
            <h2 className="text-xl font-semibold text-white">
              Temporal Change Detection
            </h2>
            <p className="text-sm text-slate-500 mt-1">
              Compare vegetation changes between two satellite acquisitions.
            </p>
          </div>

          <form
            onSubmit={handleCompare}
            className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-[#111927] border border-slate-800 rounded-xl p-6"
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
                className="w-full bg-[#090e17] border border-slate-700 rounded-lg px-3 py-3 text-sm text-white focus:outline-none focus:border-emerald-500"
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
                className="w-full bg-[#090e17] border border-slate-700 rounded-lg px-3 py-3 text-sm text-white focus:outline-none focus:border-emerald-500"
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
              <p className="md:col-span-2 text-sm text-amber-400">
                At least two processed analyses with acquisition dates are
                required for temporal comparison.
              </p>
            )}

            {earlierJobId && laterJobId && !selectionIsValid && (
              <p className="md:col-span-2 text-sm text-amber-400">
                Choose two different analyses and place the older acquisition
                first.
              </p>
            )}

            <div className="md:col-span-2 flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={comparisonLoading || !selectionIsValid}
                className="bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 disabled:cursor-not-allowed text-slate-950 font-medium text-sm px-5 py-3 rounded-lg transition-colors"
              >
                {comparisonLoading ? "Comparing imagery..." : "Compare analyses"}
              </button>
              <button
                type="button"
                onClick={refreshHistory}
                disabled={historyLoading}
                className="text-sm text-slate-400 hover:text-white disabled:opacity-50"
              >
                {historyLoading ? "Refreshing..." : "Refresh history"}
              </button>
            </div>

            {historyError && (
              <p className="md:col-span-2 text-sm text-red-400">
                {historyError}
              </p>
            )}
            {comparisonError && (
              <p className="md:col-span-2 text-sm text-red-400">
                {comparisonError}
              </p>
            )}
          </form>

          {/* Comparison results */}
          {comparisonResult && (
            <div className="space-y-6">
              <div className="flex flex-wrap gap-3 text-sm text-slate-400">
                <span>
                  Earlier: {formatDate(comparisonResult.earlier.acquisition_date)}
                </span>
                <span>→</span>
                <span>
                  Later: {formatDate(comparisonResult.later.acquisition_date)}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
                <div className="bg-[#111927] border border-slate-800 rounded-xl p-5">
                  <p className="text-sm text-slate-400">Mean NDVI change</p>
                  <h3 className="text-3xl font-semibold mt-3 text-white">
                    {comparisonResult.results.mean_ndvi_change.toFixed(3)}
                  </h3>
                </div>

                <div className="bg-[#111927] border border-slate-800 rounded-xl p-5">
                  <p className="text-sm text-slate-400">Vegetation gain</p>
                  <h3 className="text-3xl font-semibold mt-3 text-emerald-400">
                    {comparisonResult.results.vegetation_gain.percentage.toFixed(2)}%
                  </h3>
                  <p className="text-xs text-slate-500 mt-2">
                    {comparisonResult.results.vegetation_gain.pixels.toLocaleString()} pixels
                  </p>
                </div>

                <div className="bg-[#111927] border border-slate-800 rounded-xl p-5">
                  <p className="text-sm text-slate-400">Vegetation loss</p>
                  <h3 className="text-3xl font-semibold mt-3 text-red-400">
                    {comparisonResult.results.vegetation_loss.percentage.toFixed(2)}%
                  </h3>
                  <p className="text-xs text-slate-500 mt-2">
                    {comparisonResult.results.vegetation_loss.pixels.toLocaleString()} pixels
                  </p>
                </div>

                <div className="bg-[#111927] border border-slate-800 rounded-xl p-5">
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
          <section className="rounded-xl border border-slate-800 bg-[#111927] p-6">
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
              <p role="alert" className="mb-4 text-sm text-red-400">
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
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-sm">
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
                        <tr
                          key={analysis.job_id}
                          className="border-t border-slate-800 text-slate-300"
                        >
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
                              : `${area.toLocaleString("en-IN", {
                                  maximumFractionDigits: 2,
                                })} ha`}
                          </td>
                          <td className="py-4 pl-3">
                            <button
                              type="button"
                              onClick={() => void handleOpenAnalysis(analysis.job_id)}
                              className="text-emerald-400 hover:text-emerald-300"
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
          <section className="rounded-xl border border-slate-800 bg-[#111927] p-6">
            <div className="mb-6">
              <h3 className="font-semibold">Analysis reports</h3>
              <p className="mt-1 text-sm text-slate-500">
                Reports include the saved statistics only. Source imagery and
                server storage details are not included.
              </p>
            </div>
            {historyError && (
              <p role="alert" className="mb-4 text-sm text-red-400">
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
              <ul className="divide-y divide-slate-800">
                {history.map((analysis) => (
                  <li
                    key={analysis.job_id}
                    className="flex flex-wrap items-center justify-between gap-4 py-4"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-200">
                        {analysis.source_filename}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        Acquired {formatDate(analysis.acquisition_date)}
                      </p>
                    </div>
                    <a
                      href={`${baseUrl}/api/analysis/${analysis.job_id}/report`}
                      className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-emerald-300 hover:border-emerald-500"
                    >
                      <Download size={15} />
                      Download CSV
                    </a>
                    <button
                      type="button"
                      onClick={() => void handleDeleteAnalysis(analysis.job_id)}
                      disabled={deletingJobId === analysis.job_id}
                      aria-label={`Delete ${analysis.source_filename}`}
                      className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-red-300 hover:border-red-500 disabled:opacity-50"
                    >
                      <Trash2 size={15} />
                      {deletingJobId === analysis.job_id ? "Deleting…" : "Delete"}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {/* Recent analyses */}
        {activeModule === "Overview" && (
        <section className="bg-[#111927] border border-slate-800 rounded-xl p-6 mt-10">
          <div className="flex flex-wrap justify-between items-center gap-3 mb-6">
            <h3 className="font-semibold">Recent analyses</h3>
            <button
              type="button"
              onClick={refreshHistory}
              className="text-xs text-emerald-400 flex items-center gap-1"
            >
              Refresh <ArrowUpRight size={14} />
            </button>
          </div>

          {historyLoading ? (
            <p className="text-sm text-slate-500 py-8 text-center">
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
                  className="flex flex-wrap items-center justify-between gap-3 border border-slate-800 rounded-lg p-4"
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
                    className={`text-xs px-2.5 py-1 rounded-full ${
                      analysis.compare_ready
                        ? "bg-emerald-500/10 text-emerald-400"
                        : "bg-amber-500/10 text-amber-400"
                    }`}
                  >
                    {analysis.compare_ready ? "Comparison ready" : "Date required"}
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleOpenAnalysis(analysis.job_id)}
                    className="text-sm text-emerald-400 hover:text-emerald-300"
                  >
                    Open
                  </button>
                </div>
              ))}
            </div>
          )}
          {historyError && (
            <p role="alert" className="mt-4 text-sm text-red-400">
              {historyError}
            </p>
          )}
        </section>
        )}
      </main>
    </div>
  );
}

export default App;
