
import { useEffect } from "react";
import {
  MapContainer,
  TileLayer,
  ImageOverlay,
  LayersControl,
  useMap,
} from "react-leaflet";
import L from "leaflet";

interface Bounds {
  west: number;
  south: number;
  east: number;
  north: number;
}

interface Props {
  jobId: string;
  bounds: Bounds;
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

export default function NDVIMap({ jobId, bounds }: Props) {
  const imageBounds: L.LatLngBoundsExpression = [
    [bounds.south, bounds.west],
    [bounds.north, bounds.east],
  ];

  const baseUrl = import.meta.env.VITE_API_BASE_URL;

  return (
    <div className="overflow-hidden rounded-xl border border-slate-800">
      <MapContainer
        bounds={imageBounds}
        className="h-[520px] w-full"
        scrollWheelZoom
      >
        <LayersControl position="topright">
          <LayersControl.BaseLayer checked name="Street map">
            <TileLayer
              attribution="&copy; OpenStreetMap contributors"
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
          </LayersControl.BaseLayer>

          <LayersControl.Overlay checked name="NDVI heatmap">
            <ImageOverlay
              url={`${baseUrl}/api/analysis/${jobId}/preview`}
              bounds={imageBounds}
              opacity={0.85}
            />
          </LayersControl.Overlay>

          <LayersControl.Overlay name="Vegetation classification">
            <ImageOverlay
              url={`${baseUrl}/api/analysis/${jobId}/classification-preview`}
              bounds={imageBounds}
              opacity={0.9}
            />
          </LayersControl.Overlay>
        </LayersControl>

        <FitBounds bounds={bounds} />
      </MapContainer>
    </div>
  );
}
