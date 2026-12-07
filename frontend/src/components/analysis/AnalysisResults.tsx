
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import { Download, Satellite } from "lucide-react";


interface AnalysisResult {
  job_id: string;
  metadata: {
    filename: string;
    width: number;
    height: number;
    band_count: number;
    crs: string | null;
  };
  statistics: {
    valid_pixels: number;
    minimum: number;
    maximum: number;
    mean: number;
    standard_deviation: number;
    histogram_data: {
      range: string;
      lower: number;
      upper: number;
      count: number;
    }[];
  };
  classification: {
    class_counts: Record<string, number>;
    total_area_hectares: number;
    total_area_km2: number;
    vegetated_area_hectares: number;
    vegetated_area_km2: number;
    vegetation_coverage_percent: number;
    dense_vegetation_area_hectares: number;
  };
}

interface Props {
  result: AnalysisResult | null;
}

const classLabels: Record<string, string> = {
  water_or_non_vegetation: "Water / Non-vegetation",
  bare_or_very_sparse: "Bare / Very sparse",
  sparse_vegetation: "Sparse vegetation",
  moderate_vegetation: "Moderate vegetation",
  dense_vegetation: "Dense vegetation",
};

function formatArea(value: number): string {
  return value.toLocaleString("en-US", {
    maximumFractionDigits: 2,
  });
}

export default function AnalysisResults({ result }: Props) {
  if (!result) {
    return (
      <div className="ui-panel flex min-h-56 flex-col items-center justify-center p-8 text-center">
        <div className="mb-4 grid h-12 w-12 place-items-center rounded-2xl border border-emerald-200/10 bg-emerald-200/[0.05]">
          <Satellite className="h-5 w-5 text-emerald-200/70" />
        </div>
        <p className="text-sm font-medium text-slate-200">
          Your analysis results will appear here
        </p>
        <p className="mt-2 max-w-xs text-xs leading-5 text-slate-500">
          Upload a GeoTIFF and choose its red and NIR bands to get started.
        </p>
      </div>
    );
  }

  const stats = result.statistics;
  const area = result.classification;

  const metrics = [
    { label: "Mean NDVI", value: stats.mean.toFixed(3) },
    { label: "Minimum NDVI", value: stats.minimum.toFixed(3) },
    { label: "Maximum NDVI", value: stats.maximum.toFixed(3) },
    {
      label: "Standard deviation",
      value: stats.standard_deviation.toFixed(3),
    },
  ];

  const areaMetrics = [
    {
      label: "Total analyzed area",
      value: formatArea(area.total_area_km2),
      unit: "km²",
      description: `${formatArea(area.total_area_hectares)} hectares`,
    },
    {
      label: "Vegetated area",
      value: formatArea(area.vegetated_area_km2),
      unit: "km²",
      description: `${formatArea(area.vegetated_area_hectares)} hectares`,
    },
    {
      label: "Vegetation coverage",
      value: area.vegetation_coverage_percent.toFixed(1),
      unit: "%",
      description: "Pixels with NDVI ≥ 0.2",
    },
    {
      label: "Dense vegetation",
      value: formatArea(area.dense_vegetation_area_hectares),
      unit: "ha",
      description: "Pixels with NDVI ≥ 0.6",
    },
  ];

  return (
    <div className="space-y-6">

      {/* Analysis overview */}
      <section className="ui-panel p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[10px] font-semibold tracking-[0.16em] text-emerald-200/60">
              COMPLETED ANALYSIS
            </p>
            <h2 className="mt-1 text-lg font-semibold text-white">
              Analysis overview
            </h2>
          </div>
          <span className="inline-flex items-center gap-2 rounded-full border border-emerald-200/15 bg-emerald-200/[0.06] px-3 py-1.5 text-xs font-medium text-emerald-100">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
            Complete
          </span>
        </div>

        <p className="mt-3 truncate text-sm text-slate-400" title={result.metadata.filename}>
          {result.metadata.filename}
        </p>

        <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
          {metrics.map((metric) => (
            <div
              key={metric.label}
              className="metric-tile p-3 sm:p-4"
            >
              <p className="text-xs text-slate-500">{metric.label}</p>
              <p className="mt-2 text-xl font-semibold tracking-tight text-emerald-200 sm:text-2xl">
                {metric.value}
              </p>
            </div>
          ))}
        </div>

        <div className="mt-5 flex flex-wrap gap-2 border-t border-white/10 pt-4">
          {[
            ["ndvi", "Download NDVI GeoTIFF"],
            ["classification", "Download classification GeoTIFF"],
          ].map(([asset, label]) => (
            <a
              key={asset}
              href={`${import.meta.env.VITE_API_BASE_URL ?? ""}/api/analysis/${result.job_id}/download?asset=${asset}`}
              className="btn-secondary inline-flex items-center gap-2 px-3 py-2 text-sm"
            >
              <Download size={15} />
              {label}
            </a>
          ))}
        </div>
      </section>

      {/* Area analytics */}
      <section className="ui-panel p-5 sm:p-6">
        <div>
          <p className="text-[10px] font-semibold tracking-[0.16em] text-emerald-200/60">
            SPATIAL SUMMARY
          </p>
          <h2 className="text-lg font-semibold text-white">
            Green cover analytics
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Area measurements derived from vegetation classification
          </p>
        </div>

        <div className="area-metrics-grid mt-5">
          {areaMetrics.map((metric, index) => (
            <div
              key={metric.label}
              className="metric-tile min-w-0 p-4"
            >
              <p className="text-xs text-slate-500">
                {metric.label}
              </p>

              <div className="mt-3 flex flex-wrap items-baseline gap-x-1">
                <span
                  className={`min-w-0 text-2xl font-semibold ${
                    index === 2
                      ? "text-emerald-400"
                      : "text-white"
                  }`}
                >
                  {metric.value}
                </span>
                <span className="shrink-0 whitespace-nowrap text-sm text-slate-400">
                  {metric.unit}
                </span>
              </div>

              <p className="mt-2 text-xs text-slate-500">
                {metric.description}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* NDVI distribution chart */}
      <section className="ui-panel p-5 sm:p-6">
        <p className="text-[10px] font-semibold tracking-[0.16em] text-emerald-200/60">
          PIXEL DISTRIBUTION
        </p>
        <h2 className="mt-1 text-lg font-semibold text-white">
          NDVI distribution
        </h2>
        <p className="mt-1 text-sm text-slate-400">
          Pixel distribution across NDVI value ranges
        </p>

        <div className="mt-6 h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={stats.histogram_data}
              margin={{ top: 10, right: 12, left: 8, bottom: 25 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke="#294137"
                vertical={false}
              />

              <XAxis
                dataKey="range"
                stroke="#668072"
                tick={{ fill: "#9bad9f", fontSize: 10 }}
                interval={3}
                angle={-30}
                textAnchor="end"
                height={55}
              />

              <YAxis
                stroke="#668072"
                tick={{ fill: "#9bad9f", fontSize: 11 }}
                tickFormatter={(value) =>
                  Number(value).toLocaleString()
                }
                width={75}
              />

              <Tooltip
                contentStyle={{
                  backgroundColor: "#10221b",
                  border: "1px solid #365343",
                  borderRadius: "12px",
                  color: "#f8fafc",
                }}
                labelStyle={{ color: "#cbd5e1" }}
                formatter={(value) => [
                  Number(value).toLocaleString(),
                  "Pixels",
                ]}
                labelFormatter={(label) => `NDVI: ${label}`}
              />

              <Bar
                dataKey="count"
                fill="#78dfa0"
                radius={[4, 4, 0, 0]}
                maxBarSize={32}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="mt-2 flex justify-between text-xs text-slate-500">
          <span>NDVI value range</span>
          <span>Number of pixels</span>
        </div>
      </section>

      {/* Raster information */}
      <section className="ui-panel p-5 sm:p-6">
        <p className="text-[10px] font-semibold tracking-[0.16em] text-emerald-200/60">
          SOURCE DATA
        </p>
        <h2 className="mt-1 text-lg font-semibold text-white">
          Raster information
        </h2>

        <div className="mt-4 grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
          <div>
            <p className="text-slate-500">Dimensions</p>
            <p className="mt-1 text-white">
              {result.metadata.width} × {result.metadata.height}
            </p>
          </div>

          <div>
            <p className="text-slate-500">Bands</p>
            <p className="mt-1 text-white">
              {result.metadata.band_count}
            </p>
          </div>

          <div>
            <p className="text-slate-500">CRS</p>
            <p className="mt-1 break-all text-white">
              {result.metadata.crs ?? "Not available"}
            </p>
          </div>

          <div>
            <p className="text-slate-500">Valid pixels</p>
            <p className="mt-1 text-white">
              {stats.valid_pixels.toLocaleString()}
            </p>
          </div>
        </div>
      </section>

      {/* Vegetation classification */}
      <section className="ui-panel p-5 sm:p-6">
        <p className="text-[10px] font-semibold tracking-[0.16em] text-emerald-200/60">
          CLASS BREAKDOWN
        </p>
        <h2 className="mt-1 text-lg font-semibold text-white">
          Vegetation distribution
        </h2>

        <div className="mt-5 space-y-4">
          {Object.entries(result.classification.class_counts).map(
            ([key, count]) => {
              const percentage =
                stats.valid_pixels > 0
                  ? (count / stats.valid_pixels) * 100
                  : 0;

              return (
                <div key={key}>
                  <div className="mb-2 flex justify-between gap-4 text-sm">
                    <span className="text-slate-300">
                      {classLabels[key] ?? key}
                    </span>
                    <span className="text-slate-400">
                      {percentage.toFixed(1)}%
                    </span>
                  </div>

                  <div className="h-2 overflow-hidden rounded-full bg-white/[0.06]">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-lime-300"
                      style={{ width: `${percentage}%` }}
                    />
                  </div>
                </div>
              );
            }
          )}
        </div>
      </section>
    </div>
  );
}
