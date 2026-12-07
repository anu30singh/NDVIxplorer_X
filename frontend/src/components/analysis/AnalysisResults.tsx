
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import { Download } from "lucide-react";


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
  return value.toLocaleString("en-IN", {
    maximumFractionDigits: 2,
  });
}

export default function AnalysisResults({ result }: Props) {
  if (!result) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-8 text-center">
        <p className="text-sm text-slate-400">
          Upload a raster to view its analysis results.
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
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <h2 className="text-lg font-semibold text-white">
          Analysis overview
        </h2>

        <p className="mt-1 text-sm text-slate-400">
          {result.metadata.filename}
        </p>

        <div className="mt-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
          {metrics.map((metric) => (
            <div
              key={metric.label}
              className="rounded-lg bg-slate-950 p-4"
            >
              <p className="text-xs text-slate-500">{metric.label}</p>
              <p className="mt-2 text-2xl font-semibold text-emerald-400">
                {metric.value}
              </p>
            </div>
          ))}
        </div>

        <div className="mt-5 flex flex-wrap gap-3 border-t border-slate-800 pt-4">
          {[
            ["ndvi", "Download NDVI GeoTIFF"],
            ["classification", "Download classification GeoTIFF"],
          ].map(([asset, label]) => (
            <a
              key={asset}
              href={`${import.meta.env.VITE_API_BASE_URL ?? ""}/api/analysis/${result.job_id}/download?asset=${asset}`}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-emerald-300 hover:border-emerald-500"
            >
              <Download size={15} />
              {label}
            </a>
          ))}
        </div>
      </section>

      {/* Area analytics */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <div>
          <h2 className="text-lg font-semibold text-white">
            Green cover analytics
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Area measurements derived from vegetation classification
          </p>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {areaMetrics.map((metric, index) => (
            <div
              key={metric.label}
              className="rounded-lg border border-slate-800 bg-slate-950 p-4"
            >
              <p className="text-xs text-slate-500">
                {metric.label}
              </p>

              <div className="mt-3 flex items-baseline gap-1">
                <span
                  className={`text-2xl font-semibold ${
                    index === 2
                      ? "text-emerald-400"
                      : "text-white"
                  }`}
                >
                  {metric.value}
                </span>
                <span className="text-sm text-slate-400">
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
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <h2 className="text-lg font-semibold text-white">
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
                stroke="#334155"
                vertical={false}
              />

              <XAxis
                dataKey="range"
                stroke="#64748b"
                tick={{ fill: "#94a3b8", fontSize: 10 }}
                interval={3}
                angle={-30}
                textAnchor="end"
                height={55}
              />

              <YAxis
                stroke="#64748b"
                tick={{ fill: "#94a3b8", fontSize: 11 }}
                tickFormatter={(value) =>
                  Number(value).toLocaleString()
                }
                width={75}
              />

              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  border: "1px solid #334155",
                  borderRadius: "8px",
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
                fill="#10b981"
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
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <h2 className="text-lg font-semibold text-white">
          Raster information
        </h2>

        <div className="mt-4 grid grid-cols-2 gap-4 text-sm">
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
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <h2 className="text-lg font-semibold text-white">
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

                  <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full rounded-full bg-emerald-500"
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
