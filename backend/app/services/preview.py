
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


def generate_change_preview(
    input_path: str,
    output_path: str,
    max_size: int = 1024,
    change_threshold: float = 0.05,
    max_change: float = 0.5,
) -> dict:

    with rasterio.open(input_path) as src:

        if src.crs is None:
            raise ValueError("Raster CRS is required for map preview")

        scale = min(1.0, max_size / max(src.width, src.height))

        width = max(1, int(src.width * scale))
        height = max(1, int(src.height * scale))

        change = src.read(
            1,
            out_shape=(height, width),
            masked=True,
            resampling=Resampling.nearest,
        )

        values = change.data.astype(np.float32)

        valid = (
            ~np.ma.getmaskarray(change)
            & np.isfinite(values)
            & (values != -9999)
        )

        # Keep invalid pixels safe during color calculations.
        safe_values = np.where(valid, values, 0.0)

        # Normalize negative and positive changes independently.
        normalized = np.clip(
            safe_values / max_change,
            -1.0,
            1.0,
        )

        # Red = vegetation loss, white = stable, green = vegetation gain.
        loss_color = np.array([210, 55, 55], dtype=np.float32)
        stable_color = np.array([245, 245, 245], dtype=np.float32)
        gain_color = np.array([35, 155, 80], dtype=np.float32)

        rgb = np.empty((height, width, 3), dtype=np.float32)

        negative = normalized < 0
        positive = normalized > 0

        # Interpolate red -> white for negative changes.
        negative_factor = np.clip(
            (normalized + 1.0),
            0.0,
            1.0,
        )[..., None]

        rgb[negative] = (
            loss_color * (1 - negative_factor[negative])
            + stable_color * negative_factor[negative]
        )

        # Interpolate white -> green for positive changes.
        positive_factor = np.clip(
            normalized,
            0.0,
            1.0,
        )[..., None]

        rgb[positive] = (
            stable_color * (1 - positive_factor[positive])
            + gain_color * positive_factor[positive]
        )

        rgb[~negative & ~positive] = stable_color

        # Keep small changes visually neutral.
        stable = np.abs(safe_values) <= change_threshold
        rgb[stable] = stable_color

        rgba = np.zeros((height, width, 4), dtype=np.uint8)
        rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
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
            "change_threshold": change_threshold,
            "max_change": max_change,
        }
