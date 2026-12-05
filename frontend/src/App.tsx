
import {
  Satellite,
  LayoutDashboard,
  Leaf,
  Map,
  GitCompareArrows,
  FileBarChart,
  Settings,
  Bell,
  Search,
  Plus,
  Upload,
  ArrowUpRight,
  Activity,
} from "lucide-react";
import { useState } from "react";
import GeoTIFFUpload from "./components/upload/GeoTIFFUpload";
import AnalysisResults from "./components/analysis/AnalysisResults";
import NDVIMap from "./components/map/NDVIMap";

const navigation = [
  { label: "Overview", icon: LayoutDashboard },
  { label: "NDVI Analysis", icon: Satellite },
  { label: "Vegetation", icon: Leaf },
  { label: "Change Detection", icon: GitCompareArrows },
  { label: "Reports", icon: FileBarChart },
];

function App() {
  const [analysisResult, setAnalysisResult] = useState<any>(null);

  return (
    
    <div className="min-h-screen bg-[#090e17] text-slate-200 flex">

      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-slate-800/80 p-6 flex flex-col">

        <div className="flex items-center gap-3 mb-12">
          <div className="w-10 h-10 rounded-xl bg-emerald-500/10 flex items-center justify-center">
            <Satellite className="text-emerald-400" size={23} />
          </div>
          <div>
            <h1 className="font-semibold text-lg tracking-tight">
              NDVIxplorer
            </h1>
            <p className="text-[11px] text-slate-500">
              GEOSPATIAL INTELLIGENCE
            </p>
          </div>
        </div>

        <p className="text-[10px] font-semibold tracking-[0.15em] text-slate-500 mb-4">
          WORKSPACE
        </p>

        <nav className="space-y-1">
          {navigation.map((item, index) => {
            const Icon = item.icon;

            return (
              <button
                key={item.label}
                className={`w-full flex items-center gap-3 px-3 py-3 rounded-lg text-sm transition-colors ${
                  index === 0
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
          <button className="flex items-center gap-3 text-sm text-slate-400 hover:text-white">
            <Settings size={18} />
            Settings
          </button>
          <p className="text-xs text-slate-600 mt-6">
            NDVIxplorer v2.0
          </p>
        </div>
      </aside>

      {/* Main content */}

      <main className="flex-1 min-w-0 p-6 lg:p-10"> 
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
         <GeoTIFFUpload onAnalysisComplete={setAnalysisResult} />

           <AnalysisResults result={analysisResult} />
        </div>
        {analysisResult && (
  <section className="space-y-4">
    <h2 className="text-lg font-semibold text-white">
      Spatial NDVI visualization
    </h2>

    <NDVIMap
      jobId={analysisResult.job_id}
      bounds={analysisResult.preview.bounds}
    />
  </section>
)}

        {/* Header */}
        <header className="flex justify-between items-center mb-10">
          <div>
            <p className="text-xs text-slate-500 mb-2">
              WORKSPACE / OVERVIEW
            </p>
            <h2 className="text-2xl font-semibold tracking-tight">
              Geospatial Overview
            </h2>
            <p className="text-sm text-slate-500 mt-1">
              Analyze and monitor vegetation across geographical regions.
            </p>
          </div>

          <div className="flex items-center gap-4">
            <button className="p-2 text-slate-400 hover:text-white">
              <Search size={19} />
            </button>
            <button className="p-2 text-slate-400 hover:text-white">
              <Bell size={19} />
            </button>
            <div className="w-9 h-9 rounded-full bg-emerald-500/15 border border-emerald-500/20 flex items-center justify-center text-emerald-400 text-sm font-semibold">
              A
            </div>
          </div>
        </header>

        {/* Welcome section */}
        <section className="flex flex-wrap justify-between items-center gap-4 mb-8">
          <div>
            <h3 className="text-lg font-medium">Your workspace</h3>
            <p className="text-sm text-slate-500 mt-1">
              Start exploring satellite imagery and vegetation data.
            </p>
          </div>

          <button className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-medium text-sm px-4 py-2.5 rounded-lg transition-colors">
            <Plus size={17} />
            New analysis
          </button>
        </section>

        {/* Metrics */}
        <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-8">

          {[
            {
              label: "Total Analyses",
              value: "—",
              icon: Activity,
            },
            {
              label: "Average NDVI",
              value: "—",
              icon: Leaf,
            },
            {
              label: "Green Cover",
              value: "—",
              icon: Map,
            },
            {
              label: "Monitored Regions",
              value: "—",
              icon: Satellite,
            },
          ].map((metric) => {
            const Icon = metric.icon;

            return (
              <div
                key={metric.label}
                className="bg-[#111927] border border-slate-800 rounded-xl p-5"
              >
                <div className="flex justify-between items-center">
                  <p className="text-sm text-slate-400">
                    {metric.label}
                  </p>
                  <Icon size={18} className="text-emerald-400" />
                </div>

                <h3 className="text-3xl font-semibold mt-5">
                  {metric.value}
                </h3>
                <p className="text-xs text-slate-600 mt-2">
                  No analysis data yet
                </p>
              </div>
            );
          })}
        </section>

        {/* Upload section */}
        <section className="bg-[#111927] border border-slate-800 rounded-xl p-6 lg:p-8 mb-8">
          <div className="flex justify-between items-start mb-6">
            <div>
              <h3 className="font-semibold text-lg">
                Start a new analysis
              </h3>
              <p className="text-sm text-slate-500 mt-1">
                Upload multispectral imagery to begin vegetation analysis.
              </p>
            </div>

            <Upload className="text-emerald-400" size={22} />
          </div>

          <div className="border border-dashed border-slate-700 hover:border-emerald-500/50 rounded-xl p-10 text-center transition-colors">
            <div className="w-12 h-12 rounded-xl bg-emerald-500/10 flex items-center justify-center mx-auto mb-4">
              <Upload className="text-emerald-400" size={23} />
            </div>

            <p className="font-medium text-sm">
              Upload satellite imagery
            </p>

            <p className="text-xs text-slate-500 mt-2">
              GeoTIFF formats supported
            </p>

            <p className="text-xs text-slate-600 mt-4">
              Upload functionality will be connected to the processing API next.
            </p>
          </div>
        </section>

        {/* Recent analyses */}
        <section className="bg-[#111927] border border-slate-800 rounded-xl p-6">
          <div className="flex justify-between items-center mb-6">
            <h3 className="font-semibold">
              Recent analyses
            </h3>
            <button className="text-xs text-emerald-400 flex items-center gap-1">
              View all <ArrowUpRight size={14} />
            </button>
          </div>

          <div className="text-center py-12">
            <Satellite
              size={30}
              className="mx-auto text-slate-600 mb-3"
            />
            <p className="text-sm text-slate-400">
              No analyses yet
            </p>
            <p className="text-xs text-slate-600 mt-2">
              Your processed satellite imagery will appear here.
            </p>
          </div>
        </section>

      </main>
    </div>
  );
}

export default App;
