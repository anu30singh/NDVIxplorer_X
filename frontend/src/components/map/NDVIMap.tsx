
import { useCallback, useEffect, useState } from "react";
import {
  MapContainer,
  TileLayer,
  ImageOverlay,
  LayersControl,
  GeoJSON,
  useMap,
  useMapEvents,
} from "react-leaflet";
import L from "leaflet";
import type { GeoJsonObject } from "geojson";
import api from "../../services/api";

interface Bounds {
  west: number;
  south: number;
  east: number;
  north: number;
}

interface Props {
  jobId: string;
  bounds: Bounds;
  comparisonId?: string;
  comparisonBounds?: Bounds;
  hasBoundary?: boolean;
}

interface PixelValue {
  ndvi: number | null;
  vegetation_class: string | null;
}

interface BoundaryState {
  jobId: string;
  data: GeoJsonObject;
}

interface BoundaryError {
  jobId: string;
  message: string;
}

function MapClickHandler({
  onClick,
}: {
  onClick: (latitude: number, longitude: number) => void;
}) {
  useMapEvents({
    click(event) {
      onClick(event.latlng.lat, event.latlng.lng);
    },
  });
  return null;
}

function FitBounds({ bounds }: { bounds: Bounds }) {
  const map = useMap();

  useEffect(() => {
    map.fitBounds([
      [bounds.south, bounds.west],
      [bounds.north, bounds.east],
    ]);
  }, [map, bounds]);

  return null;
}

export default function NDVIMap({
  jobId,
  bounds,
  comparisonId,
  comparisonBounds,
  hasBoundary = false,
}: Props) {
  const [opacity, setOpacity] = useState(0.85);
  const [pixelValue, setPixelValue] = useState<PixelValue | null>(null);
  const [pixelError, setPixelError] = useState("");
  const [boundaryState, setBoundaryState] = useState<BoundaryState | null>(null);
  const [boundaryErrorState, setBoundaryErrorState] =
    useState<BoundaryError | null>(null);
  const imageBounds: L.LatLngBoundsExpression = [
    [bounds.south, bounds.west],
    [bounds.north, bounds.east],
  ];

  const activeBounds = comparisonBounds ?? bounds;

  const activeImageBounds: L.LatLngBoundsExpression = [
    [activeBounds.south, activeBounds.west],
    [activeBounds.north, activeBounds.east],
  ];

  const baseUrl = import.meta.env.VITE_API_BASE_URL ?? "";

  const inspectPixel = useCallback(async (latitude: number, longitude: number) => {
    setPixelError("");
    setPixelValue(null);
    try {
      const response = await api.get<PixelValue>(
        `/api/analysis/${jobId}/pixel`,
        { params: { latitude, longitude } }
      );
      setPixelValue(response.data);
    } catch {
      setPixelError("No pixel value is available at this location.");
    }
  }, [jobId]);

  useEffect(() => {
    if (!hasBoundary) return;

    let active = true;
    api.get<GeoJsonObject>(`/api/analysis/${jobId}/boundary`)
      .then((response) => {
        if (active) {
          setBoundaryState({ jobId, data: response.data });
          setBoundaryErrorState(null);
        }
      })
      .catch(() => {
        if (active) {
          setBoundaryErrorState({
            jobId,
            message: "Study boundary could not be loaded.",
          });
        }
      });

    return () => {
      active = false;
    };
  }, [hasBoundary, jobId]);
  const boundaryData =
    boundaryState?.jobId === jobId ? boundaryState.data : null;
  const boundaryError =
    boundaryErrorState?.jobId === jobId ? boundaryErrorState.message : "";

  return (
    <div className="overflow-hidden rounded-xl border border-slate-800">
      <MapContainer
        bounds={activeImageBounds}
        className="h-[520px] w-full"
        scrollWheelZoom
      >
        <LayersControl position="topright">
          <LayersControl.BaseLayer name="Optional OpenStreetMap basemap">
            <TileLayer
              attribution="&copy; OpenStreetMap contributors"
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
          </LayersControl.BaseLayer>

          <LayersControl.Overlay checked name="NDVI heatmap">
            <ImageOverlay
              url={`${baseUrl}/api/analysis/${jobId}/preview`}
              bounds={imageBounds}
              opacity={opacity}
            />
          </LayersControl.Overlay>

          <LayersControl.Overlay name="Vegetation classification">
            <ImageOverlay
              url={`${baseUrl}/api/analysis/${jobId}/classification-preview`}
              bounds={imageBounds}
              opacity={opacity}
            />
          </LayersControl.Overlay>

          {boundaryData && (
            <LayersControl.Overlay checked name="Study boundary">
              <GeoJSON
                data={boundaryData}
                style={{ color: "#f8fafc", weight: 2, fillOpacity: 0 }}
              />
            </LayersControl.Overlay>
          )}

          {comparisonId && comparisonBounds && (
            <LayersControl.Overlay
              checked
              name="NDVI change"
            >
              <ImageOverlay
                url={`${baseUrl}/api/analysis/comparisons/${comparisonId}/preview`}
                bounds={activeImageBounds}
                opacity={opacity}
              />
            </LayersControl.Overlay>
          )}
        </LayersControl>

        <MapClickHandler onClick={inspectPixel} />
        <FitBounds bounds={activeBounds} />
      </MapContainer>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 bg-slate-950 px-4 py-3">
        <label className="flex items-center gap-3 text-xs text-slate-400">
          Layer opacity
          <input
            type="range"
            min="0.1"
            max="1"
            step="0.05"
            value={opacity}
            onChange={(event) => setOpacity(Number(event.target.value))}
            aria-label="Map layer opacity"
          />
          <span>{Math.round(opacity * 100)}%</span>
        </label>
        <p aria-live="polite" className="text-xs text-slate-400">
          {pixelError ||
            (pixelValue
              ? `NDVI: ${pixelValue.ndvi?.toFixed(3) ?? "No data"} · ${pixelValue.vegetation_class?.replaceAll("_", " ") ?? "No class"}`
              : "Select a map pixel to inspect its value")}
        </p>
        {boundaryError && (
          <p role="alert" className="w-full text-xs text-amber-400">
            {boundaryError}
          </p>
        )}
      </div>
      <div className="border-t border-slate-800 bg-slate-950 px-4 py-3">
        <p className="mb-2 text-xs font-medium text-slate-300">NDVI</p>
        <div className="flex items-center justify-between gap-3 text-xs text-slate-400">
          <span>Low</span>
          <div
            className="h-3 flex-1 rounded-full"
            style={{
              background:
                "linear-gradient(90deg, #78461e, #d2b450, #46a050, #145a2d)",
            }}
          />
          <span>High</span>
        </div>
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-[11px] text-slate-400">
          {[
            ["#64748b", "Non-vegetation"],
            ["#c2975b", "Bare"],
            ["#d9be5e", "Sparse"],
            ["#84b864", "Moderate"],
            ["#23824b", "Dense"],
          ].map(([color, label]) => (
            <span key={label} className="inline-flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="h-2.5 w-2.5 rounded-sm"
                style={{ backgroundColor: color }}
              />
              {label}
            </span>
          ))}
        </div>
        <p className="mt-2 text-[11px] text-slate-500">
          The optional OpenStreetMap layer sends map-tile requests to OpenStreetMap.
        </p>
      </div>

      {comparisonId && (
        <div className="border-t border-slate-800 bg-slate-950 px-4 py-3">
          <p className="mb-2 text-xs font-medium text-slate-300">
            NDVI CHANGE
          </p>

          <div className="flex items-center justify-between gap-3 text-xs text-slate-400">
            <span>Vegetation loss</span>

            <div className="h-3 flex-1 rounded-full bg-gradient-to-r from-[#D23737] via-[#F5F5F5] to-[#239B50]" />

            <span>Vegetation gain</span>
          </div>

          <p className="mt-2 text-[11px] text-slate-500">
            White indicates little or no NDVI change.
          </p>
        </div>
      )}
    </div>
  );
}
