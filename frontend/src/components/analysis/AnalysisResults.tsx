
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
  };
  classification: {
    class_counts: Record<string, number>;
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

  const metrics = [
    { label: "Mean NDVI", value: stats.mean.toFixed(3) },
    { label: "Minimum NDVI", value: stats.minimum.toFixed(3) },
    { label: "Maximum NDVI", value: stats.maximum.toFixed(3) },
    {
      label: "Standard deviation",
      value: stats.standard_deviation.toFixed(3),
    },
  ];

  return (
    <div className="space-y-6">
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
      </section>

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
