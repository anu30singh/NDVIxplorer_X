
import numpy as np
import rasterio


CLASS_NAMES = {
    0: "water_or_non_vegetation",
    1: "bare_or_very_sparse",
    2: "sparse_vegetation",
    3: "moderate_vegetation",
    4: "dense_vegetation",
}


def _calculate_spatial_statistics(
    ndvi_src: rasterio.io.DatasetReader,
    classification_path: str,
) -> dict:
    """
    Calculate class-wise pixel counts and area statistics.

    The classification raster must have the same dimensions,
    CRS, and transform as the NDVI raster.
    """

    if not ndvi_src.crs or not ndvi_src.crs.is_projected:
        raise ValueError(
            "Spatial area calculation requires a projected CRS."
        )

    if ndvi_src.crs.linear_units != "metre":
        raise ValueError(
            "Spatial area calculation currently supports metre-based CRS only."
        )

    transform = ndvi_src.transform

    pixel_area_m2 = abs(
        transform.a * transform.e - transform.b * transform.d
    )

    if pixel_area_m2 <= 0:
        raise ValueError("Invalid raster pixel area.")

    class_counts = {class_id: 0 for class_id in CLASS_NAMES}

    with rasterio.open(classification_path) as class_src:

        if (
            class_src.width != ndvi_src.width
            or class_src.height != ndvi_src.height
        ):
            raise ValueError(
                "NDVI and classification rasters must have identical dimensions."
            )

        if class_src.crs != ndvi_src.crs:
            raise ValueError(
                "NDVI and classification rasters must have the same CRS."
            )

        if not class_src.transform.almost_equals(ndvi_src.transform):
            raise ValueError(
                "NDVI and classification rasters must have the same transform."
            )

        total_classified_pixels = 0

        for _, window in ndvi_src.block_windows(1):

            class_data = class_src.read(
                1,
                window=window,
                masked=True,
            )

            values = class_data.compressed()

            if values.size == 0:
                continue

            for class_id in CLASS_NAMES:
                count = int(np.count_nonzero(values == class_id))
                class_counts[class_id] += count
                total_classified_pixels += count

    if total_classified_pixels == 0:
        raise ValueError(
            "Classification raster contains no valid classified pixels."
        )

    total_area_m2 = total_classified_pixels * pixel_area_m2

    class_statistics = {}

    for class_id, class_name in CLASS_NAMES.items():

        pixel_count = class_counts[class_id]
        area_m2 = pixel_count * pixel_area_m2

        class_statistics[class_name] = {
            "class_id": class_id,
            "pixels": pixel_count,
            "area_m2": round(area_m2, 2),
            "area_hectares": round(area_m2 / 10_000, 4),
            "area_km2": round(area_m2 / 1_000_000, 6),
            "percentage": round(
                (pixel_count / total_classified_pixels) * 100,
                2,
            ),
        }

    vegetated_pixels = (
        class_counts[2] +
        class_counts[3] +
        class_counts[4]
    )

    dense_pixels = class_counts[4]

    vegetated_area_m2 = vegetated_pixels * pixel_area_m2
    dense_vegetation_area_m2 = dense_pixels * pixel_area_m2

    return {
        "pixel_area_m2": round(pixel_area_m2, 4),

        "total_classified_pixels": total_classified_pixels,
        "total_area_m2": round(total_area_m2, 2),
        "total_area_hectares": round(total_area_m2 / 10_000, 4),
        "total_area_km2": round(total_area_m2 / 1_000_000, 6),

        "vegetated_area_m2": round(vegetated_area_m2, 2),
        "vegetated_area_hectares": round(
            vegetated_area_m2 / 10_000, 4
        ),
        "vegetated_area_km2": round(
            vegetated_area_m2 / 1_000_000, 6
        ),
        "vegetation_coverage_percent": round(
            (vegetated_pixels / total_classified_pixels) * 100,
            2,
        ),

        "dense_vegetation_area_m2": round(
            dense_vegetation_area_m2, 2
        ),
        "dense_vegetation_area_hectares": round(
            dense_vegetation_area_m2 / 10_000, 4
        ),

        "classes": class_statistics,
    }


def calculate_statistics(
    input_path: str,
    bins: int = 20,
    classification_path: str | None = None,
) -> dict:
    """
    Calculate NDVI statistics and optionally spatial classification statistics.

    Args:
        input_path: Path to the NDVI GeoTIFF.
        bins: Number of histogram bins.
        classification_path: Optional path to the classified vegetation GeoTIFF.

    Returns:
        Dictionary containing NDVI statistics and, when supplied,
        spatial and class-wise area statistics.
    """

    if bins < 1:
        raise ValueError("Histogram bins must be greater than zero.")

    total = 0
    total_sum = 0.0
    total_sum_sq = 0.0

    minimum = float("inf")
    maximum = float("-inf")

    histogram = np.zeros(bins, dtype=np.int64)
    bin_edges = np.linspace(-1.0, 1.0, bins + 1)

    with rasterio.open(input_path) as src:

        for _, window in src.block_windows(1):

            data = src.read(
                1,
                window=window,
                masked=True,
            )

            values = data.compressed().astype(np.float64)
            values = values[np.isfinite(values)]

            if values.size == 0:
                continue

            total += values.size

            total_sum += values.sum()
            total_sum_sq += np.square(values).sum()

            minimum = min(minimum, float(values.min()))
            maximum = max(maximum, float(values.max()))

            histogram += np.histogram(
                values,
                bins=bin_edges,
            )[0]

        if total == 0:
            raise ValueError(
                "Raster contains no valid NDVI pixels."
            )

        mean = total_sum / total

        variance = max(
            (total_sum_sq / total) - mean**2,
            0.0,
        )

        histogram_data = [
            {
                "range": (
                    f"{bin_edges[i]:.1f} to "
                    f"{bin_edges[i + 1]:.1f}"
                ),
                "lower": round(float(bin_edges[i]), 2),
                "upper": round(float(bin_edges[i + 1]), 2),
                "count": int(histogram[i]),
            }
            for i in range(bins)
        ]

        statistics = {
            "valid_pixels": total,
            "minimum": minimum,
            "maximum": maximum,
            "mean": mean,
            "standard_deviation": float(np.sqrt(variance)),
            "histogram": histogram.tolist(),
            "histogram_bins": bins,
            "histogram_data": histogram_data,
        }

        if classification_path is not None:
            statistics["spatial"] = _calculate_spatial_statistics(
                src,
                classification_path,
            )

    return statistics
