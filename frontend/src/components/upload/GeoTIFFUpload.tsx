
import { useState } from "react";
import api from "../../services/api";
import { Upload, FileImage, Loader2 } from "lucide-react";

interface AnalysisResult {
  job_id: string;
  metadata: {
    filename: string;
    width: number;
    height: number;
    band_count: number;
    crs: string | null;
    resolution: {
      x: number;
      y: number;
    };
  };
  statistics: {
    valid_pixels: number;
    minimum: number;
    maximum: number;
    mean: number;
    standard_deviation: number;
    histogram: number[];
  };
  classification: {
    class_counts: Record<string, number>;
  };
}

interface Props {
  onAnalysisComplete: (result: AnalysisResult) => void;
}

export default function GeoTIFFUpload({ onAnalysisComplete }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [redBand, setRedBand] = useState(1);
  const [nirBand, setNirBand] = useState(2);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleUpload = async () => {
    if (!file) {
      setError("Please select a GeoTIFF file.");
      return;
    }

    if (redBand === nirBand) {
      setError("Red and NIR bands must be different.");
      return;
    }

    const formData = new FormData();
    formData.append("file", file);
    formData.append("red_band", String(redBand));
    formData.append("nir_band", String(nirBand));

    try {
      setLoading(true);
      setError("");

      const response = await api.post<AnalysisResult>(
        "/api/analysis/analyze",
        formData
      );

      onAnalysisComplete(response.data);
    } catch (err: any) {
      setError(
        err.response?.data?.detail || "Unable to process the raster."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
      <div className="mb-5">
        <h2 className="text-lg font-semibold text-white">
          Upload satellite imagery
        </h2>
        <p className="mt-1 text-sm text-slate-400">
          Upload a GeoTIFF to generate vegetation intelligence.
        </p>
      </div>

      <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-slate-600 bg-slate-950/50 px-6 py-10 transition hover:border-emerald-500">
        {file ? (
          <FileImage className="mb-3 h-8 w-8 text-emerald-400" />
        ) : (
          <Upload className="mb-3 h-8 w-8 text-slate-400" />
        )}

        <span className="text-sm font-medium text-white">
          {file ? file.name : "Choose a GeoTIFF file"}
        </span>

        <span className="mt-2 text-xs text-slate-500">
          Supported formats: .tif, .tiff
        </span>

        <input
          type="file"
          accept=".tif,.tiff,image/tiff"
          className="hidden"
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            setError("");
          }}
        />
      </label>

      <div className="mt-5 grid grid-cols-2 gap-4">
        <div>
          <label className="mb-2 block text-sm text-slate-300">
            Red band
          </label>
          <input
            type="number"
            min={1}
            value={redBand}
            onChange={(event) => setRedBand(Number(event.target.value))}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white outline-none focus:border-emerald-500"
          />
        </div>

        <div>
          <label className="mb-2 block text-sm text-slate-300">
            NIR band
          </label>
          <input
            type="number"
            min={1}
            value={nirBand}
            onChange={(event) => setNirBand(Number(event.target.value))}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white outline-none focus:border-emerald-500"
          />
        </div>
      </div>

      {error && (
        <p className="mt-4 text-sm text-red-400">{error}</p>
      )}

      <button
        onClick={handleUpload}
        disabled={!file || loading}
        className="mt-6 flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-500 px-4 py-3 font-medium text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {loading ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            Processing raster...
          </>
        ) : (
          "Generate NDVI analysis"
        )}
      </button>
    </section>
  );
}
