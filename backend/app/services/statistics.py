
import numpy as np
import rasterio


def calculate_statistics(input_path: str, bins: int = 20) -> dict:
    total = 0
    total_sum = 0.0
    total_sum_sq = 0.0
    minimum = float("inf")
    maximum = float("-inf")
    histogram = np.zeros(bins, dtype=np.int64)

    bin_edges = np.linspace(-1.0, 1.0, bins + 1)

    with rasterio.open(input_path) as src:
        for _, window in src.block_windows(1):
            data = src.read(1, window=window, masked=True)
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
                bins=bin_edges
            )[0]

    if total == 0:
        raise ValueError("Raster contains no valid NDVI pixels")

    mean = total_sum / total
    variance = max((total_sum_sq / total) - mean**2, 0.0)

    histogram_data = [
        {
            "range": f"{bin_edges[i]:.1f} to {bin_edges[i + 1]:.1f}",
            "lower": round(float(bin_edges[i]), 2),
            "upper": round(float(bin_edges[i + 1]), 2),
            "count": int(histogram[i]),
        }
        for i in range(bins)
    ]

    return {
        "valid_pixels": total,
        "minimum": minimum,
        "maximum": maximum,
        "mean": mean,
        "standard_deviation": float(np.sqrt(variance)),
        "histogram": histogram.tolist(),
        "histogram_bins": bins,
        "histogram_data": histogram_data,
    }
