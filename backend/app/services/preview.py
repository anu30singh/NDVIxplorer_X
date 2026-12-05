
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds


def generate_ndvi_preview(
    input_path: str,
    output_path: str,
    max_size: int = 1024,
) -> dict:

    with rasterio.open(input_path) as src:

        if src.crs is None:
            raise ValueError("Raster CRS is required for map preview")

        scale = min(1.0, max_size / max(src.width, src.height))

        width = max(1, int(src.width * scale))
        height = max(1, int(src.height * scale))

        ndvi = src.read(
            1,
            out_shape=(height, width),
            masked=True,
            resampling=Resampling.nearest,
        )

        values = ndvi.data.astype(np.float32)

        valid = (
            ~np.ma.getmaskarray(ndvi)
            & np.isfinite(values)
            & (values != -9999)
        )

        normalized = np.clip((values + 1.0) / 2.0, 0, 1)

        # Green-focused NDVI color ramp: brown -> yellow -> green
        stops = np.array([
            [120, 70, 30],
            [210, 180, 80],
            [170, 210, 100],
            [70, 160, 80],
            [20, 90, 45],
        ], dtype=np.float32)

        positions = normalized * (len(stops) - 1)
        lower = np.floor(positions).astype(int)
        upper = np.minimum(lower + 1, len(stops) - 1)
        fraction = (positions - lower)[..., None]

        rgb = (
            stops[lower] * (1 - fraction)
            + stops[upper] * fraction
        ).astype(np.uint8)

        rgba = np.zeros((height, width, 4), dtype=np.uint8)
        rgba[..., :3] = rgb
        rgba[..., 3] = np.where(valid, 255, 0).astype(np.uint8)

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgba, mode="RGBA").save(output_path)

        west, south, east, north = transform_bounds(
            src.crs,
            "EPSG:4326",
            *src.bounds,
            densify_pts=21,
        )

        return {
            "preview_path": output_path,
            "bounds": {
                "west": west,
                "south": south,
                "east": east,
                "north": north,
            },
            "width": width,
            "height": height,
        }
