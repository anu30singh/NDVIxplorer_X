
import { useState } from "react";
import axios from "axios";
import api from "../../services/api";
import {
  Upload,
  FileImage,
  FileJson,
  Loader2,
  CalendarDays,
} from "lucide-react";

interface SpatialClass {
  class_id: number;
  pixels: number;
  area_m2: number;
  area_hectares: number;
  area_km2: number;
  percentage: number;
}

interface SpatialStatistics {
  pixel_area_m2: number;
  total_classified_pixels: number;
  total_area_m2: number;
  total_area_hectares: number;
  total_area_km2: number;
  vegetated_area_m2: number;
  vegetated_area_hectares: number;
  vegetated_area_km2: number;
  vegetation_coverage_percent: number;
  dense_vegetation_area_m2: number;
  dense_vegetation_area_hectares: number;
  classes: Record<string, SpatialClass>;
}

interface AnalysisResult {
  job_id: string;
  acquisition_date: string | null;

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

  preview: {
    url: string;
    bounds: {
      west: number;
      south: number;
      east: number;
      north: number;
    };
    width: number;
    height: number;
  };

  statistics: {
    valid_pixels: number;
    minimum: number;
    maximum: number;
    mean: number;
    standard_deviation: number;
    histogram: number[];
    histogram_bins: number;
    histogram_data: {
      range: string;
      lower: number;
      upper: number;
      count: number;
    }[];
    spatial?: SpatialStatistics;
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

  boundary: {
    width: number;
    height: number;
    crs: string;
  } | null;

  classification_preview: {
    url: string;
    width: number;
    height: number;
  };
}

interface QueuedAnalysis {
  job_id: string;
  status: "queued";
}

interface Props {
  onAnalysisComplete: (result: AnalysisResult) => void;
}

export default function GeoTIFFUpload({
  onAnalysisComplete,
}: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [boundaryFile, setBoundaryFile] = useState<File | null>(null);

  const [redBand, setRedBand] = useState(1);
  const [nirBand, setNirBand] = useState(2);
  const [acquisitionDate, setAcquisitionDate] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleUpload = async () => {
    if (!file) {
      setError("Please select a GeoTIFF file.");
      return;
    }

    if (
      !Number.isInteger(redBand) ||
      !Number.isInteger(nirBand) ||
      redBand < 1 ||
      nirBand < 1
    ) {
      setError("Band numbers must be valid positive integers.");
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

    if (boundaryFile) {
      formData.append("boundary_file", boundaryFile);
    }

    if (acquisitionDate) {
      formData.append("acquisition_date", acquisitionDate);
    }

    try {
      setLoading(true);
      setError("");

      const response = await api.post<AnalysisResult | QueuedAnalysis>(
        "/api/analysis/analyze",
        formData
      );

      if ("statistics" in response.data) {
        onAnalysisComplete(response.data);
      } else {
        let completed = false;
        for (let attempt = 0; attempt < 1800; attempt += 1) {
          await new Promise((resolve) => window.setTimeout(resolve, 2000));
          const job = await api.get<AnalysisResult & {
            status: string;
            error?: string | null;
          }>(`/api/analysis/${response.data.job_id}`);

          if (job.data.status === "completed") {
            onAnalysisComplete(job.data);
            completed = true;
            break;
          }
          if (job.data.status === "failed") {
            throw new Error(job.data.error || "Raster processing failed.");
          }
        }
        if (!completed) {
          throw new Error(
            "Analysis is taking longer than expected. Check history again shortly."
          );
        }
      }
    } catch (err: unknown) {
      if (axios.isAxiosError<{ detail?: string }>(err)) {
        setError(
          err.response?.data?.detail || "Unable to process the raster."
        );
      } else {
        setError(
          err instanceof Error ? err.message : "Unable to process the raster."
        );
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="ui-panel p-5 sm:p-6">
      <div className="mb-6">
        <p className="text-[10px] font-semibold tracking-[0.16em] text-emerald-200/60">
          NEW ANALYSIS
        </p>
        <h2 className="mt-1 text-lg font-semibold text-white">
          Upload satellite imagery
        </h2>

        <p className="mt-1 text-sm text-slate-400">
          Upload imagery and optionally select a geographic study area.
        </p>
      </div>

      {/* GeoTIFF upload */}
      <label className="file-dropzone flex cursor-pointer flex-col items-center justify-center px-5 py-9 text-center sm:px-6">
        {file ? (
          <FileImage className="mb-3 h-9 w-9 text-emerald-300" />
        ) : (
          <span className="mb-3 grid h-12 w-12 place-items-center rounded-2xl bg-emerald-300/10">
            <Upload className="h-5 w-5 text-emerald-200" />
          </span>
        )}

        <span className="max-w-full break-all text-sm font-medium text-white">
          {file ? file.name : "Choose a GeoTIFF to get started"}
        </span>

        <span className="mt-2 text-xs leading-5 text-slate-400">
          Browse your files · GeoTIFF formats .tif and .tiff
        </span>

        <input
          type="file"
          accept=".tif,.tiff,image/tiff"
          className="sr-only"
          aria-label="Choose a GeoTIFF file"
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            setError("");
            event.target.value = "";
          }}
        />
      </label>

      {/* Acquisition date */}
      <div className="mt-5">
        <label
          htmlFor="acquisition-date"
          className="mb-2 flex items-center gap-2 text-sm font-medium text-white"
        >
          <CalendarDays className="h-4 w-4 text-emerald-400" />

          Satellite acquisition date

          <span className="text-xs font-normal text-slate-500">
            Optional
          </span>
        </label>

        <input
          id="acquisition-date"
          type="date"
          value={acquisitionDate}
          onChange={(event) =>
            setAcquisitionDate(event.target.value)
          }
          className="ui-input px-3 py-2"
        />

        <p className="mt-2 text-xs text-slate-500">
          Select the date when the satellite image was captured.
          This is used for temporal comparisons.
        </p>
      </div>

      {/* Optional boundary upload */}
      <div className="mt-5">
        <div className="mb-2">
          <h3 className="text-sm font-medium text-white">
            Study area boundary

            <span className="ml-2 text-xs font-normal text-slate-500">
              Optional
            </span>
          </h3>

          <p className="mt-1 text-xs text-slate-500">
            Upload a GeoJSON polygon to restrict analysis to a
            specific geographic area.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label
            htmlFor="boundary-file"
            className="file-dropzone flex min-w-0 flex-1 cursor-pointer items-center gap-3 p-4"
          >
            <FileJson className="h-7 w-7 shrink-0 text-emerald-300" />

            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-white">
                {boundaryFile
                  ? boundaryFile.name
                  : "Choose GeoJSON boundary"}
              </p>

              <p className="mt-1 text-xs text-slate-400">
                {boundaryFile
                  ? "Boundary selected"
                  : ".geojson or .json · optional"}
              </p>
            </div>

            <input
              id="boundary-file"
              type="file"
              accept=".geojson,.json,application/geo+json,application/json"
              className="sr-only"
              onChange={(event) => {
                const selectedFile =
                  event.target.files?.[0] ?? null;

                if (
                  selectedFile &&
                  !selectedFile.name.toLowerCase().endsWith(".geojson") &&
                  !selectedFile.name.toLowerCase().endsWith(".json")
                ) {
                  setError("Please select a valid GeoJSON file.");
                  event.target.value = "";
                  return;
                }

                setBoundaryFile(selectedFile);
                setError("");
                event.target.value = "";
              }}
            />
          </label>

          {boundaryFile && (
            <button
              type="button"
              onClick={() => {
                setBoundaryFile(null);
                setError("");
              }}
              className="shrink-0 rounded-xl border border-rose-300/15 px-3 py-2 text-xs text-rose-200 transition hover:border-rose-300/35 hover:bg-rose-400/[0.06]"
            >
              Remove
            </button>
          )}
        </div>

        <p className="mt-2 text-xs text-slate-500">
          GeoJSON coordinates must use WGS84 (EPSG:4326).
        </p>
      </div>

      {/* Band selection */}
      <div className="mt-5 grid grid-cols-2 gap-4">
        <div>
          <label htmlFor="red-band" className="mb-2 block text-sm text-slate-300">
            Red band
          </label>

          <input
            id="red-band"
            type="number"
            min={1}
            step={1}
            value={redBand}
            onChange={(event) =>
              setRedBand(Number(event.target.value))
            }
            className="ui-input px-3 py-2"
          />
        </div>

        <div>
          <label htmlFor="nir-band" className="mb-2 block text-sm text-slate-300">
            NIR band
          </label>

          <input
            id="nir-band"
            type="number"
            min={1}
            step={1}
            value={nirBand}
            onChange={(event) =>
              setNirBand(Number(event.target.value))
            }
            className="ui-input px-3 py-2"
          />
        </div>
      </div>

      {error && (
        <p role="alert" className="alert-error mt-4 text-sm">
          {error}
        </p>
      )}

      <button
        onClick={handleUpload}
        disabled={!file || loading}
        className="btn-primary mt-6 flex min-h-12 w-full items-center justify-center gap-2 px-4 py-3 font-semibold disabled:opacity-50"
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

      <p className="mt-3 text-center text-xs text-slate-500">
        {boundaryFile
          ? "Analysis will be restricted to the selected boundary."
          : "Without a boundary, the entire raster will be analyzed."}
      </p>
    </section>
  );
}
