
import json
from pathlib import Path

import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom


def clip_raster_to_boundary(
    input_path: str,
    boundary_path: str,
    output_path: str,
) -> dict:

    with open(boundary_path, "r", encoding="utf-8") as file:
        geojson = json.load(file)

    geojson_type = geojson.get("type")

    if geojson_type == "FeatureCollection":
        features = geojson.get("features", [])
        geometries = [
            feature.get("geometry")
            for feature in features
            if feature.get("geometry")
        ]

    elif geojson_type == "Feature":
        geometry = geojson.get("geometry")
        geometries = [geometry] if geometry else []

    elif geojson_type in ("Polygon", "MultiPolygon"):
        geometries = [geojson]

    else:
        raise ValueError("Unsupported GeoJSON geometry type")

    if not geometries:
        raise ValueError("GeoJSON contains no valid geometries")

    with rasterio.open(input_path) as src:

        if src.crs is None:
            raise ValueError("Input raster has no CRS")

        # GeoJSON coordinates are interpreted as EPSG:4326.
        projected_geometries = [
            transform_geom(
                "EPSG:4326",
                src.crs,
                geometry,
            )
            for geometry in geometries
        ]

        try:
            clipped_data, clipped_transform = mask(
                src,
                projected_geometries,
                crop=True,
                filled=False,
            )
        except ValueError as error:
            raise ValueError(
                "Boundary does not overlap the raster extent"
            ) from error

        if clipped_data.shape[1] == 0 or clipped_data.shape[2] == 0:
            raise ValueError("Clipped raster contains no pixels")

        profile = src.profile.copy()
        profile.update(
            height=clipped_data.shape[1],
            width=clipped_data.shape[2],
            transform=clipped_transform,
            compress="deflate",
        )

        # Preserve valid pixels and write a dataset mask.
        valid_mask = ~clipped_data.mask.any(axis=0)

        with rasterio.open(output_path, "w", **profile) as dst:
            dst.write(clipped_data.filled(0))
            dst.write_mask(valid_mask.astype("uint8") * 255)

    return {
        "output_path": output_path,
        "width": clipped_data.shape[2],
        "height": clipped_data.shape[1],
        "crs": str(src.crs),
    }
