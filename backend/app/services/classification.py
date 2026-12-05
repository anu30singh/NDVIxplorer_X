
import numpy as np
import rasterio


def classify_vegetation(
    input_path: str,
    output_path: str,
    thresholds: tuple = (0.0, 0.2, 0.4, 0.6),
) -> dict:

    with rasterio.open(input_path) as src:

        if src.crs is None or not src.crs.is_projected:
            raise ValueError(
                "Area calculation requires a projected CRS in metres."
            )

        if src.crs.linear_units != "metre":
            raise ValueError(
                "Area calculation currently supports metre-based projected CRS only."
            )

        transform = src.transform

        # Pixel area from the affine transformation.
        pixel_area_m2 = abs(
            transform.a * transform.e
            - transform.b * transform.d
        )

        if pixel_area_m2 <= 0:
            raise ValueError("Invalid raster pixel dimensions.")

        profile = src.profile.copy()
        profile.update(
            count=1,
            dtype="uint8",
            nodata=255,
            compress="deflate",
        )

        classes = {
            "water_or_non_vegetation": 0,
            "bare_or_very_sparse": 1,
            "sparse_vegetation": 2,
            "moderate_vegetation": 3,
            "dense_vegetation": 4,
        }

        counts = {name: 0 for name in classes}
        areas = {name: 0.0 for name in classes}

        with rasterio.open(output_path, "w", **profile) as dst:

            for _, window in src.block_windows(1):

                ndvi = src.read(
                    1, window=window, masked=True
                ).astype(np.float32)

                values = ndvi.data
                valid = (
                    ~np.ma.getmaskarray(ndvi)
                    & np.isfinite(values)
                )

                result = np.full(
                    values.shape, 255, dtype=np.uint8
                )

                t0, t1, t2, t3 = thresholds

                result[valid & (values < t0)] = 0
                result[valid & (values >= t0) & (values < t1)] = 1
                result[valid & (values >= t1) & (values < t2)] = 2
                result[valid & (values >= t2) & (values < t3)] = 3
                result[valid & (values >= t3)] = 4

                dst.write(result, 1, window=window)

                for name, class_id in classes.items():
                    class_count = int(
                        np.count_nonzero(result == class_id)
                    )

                    counts[name] += class_count
                    areas[name] += class_count * pixel_area_m2

    total_area_m2 = sum(areas.values())

    vegetated_area_m2 = sum(
        areas[name]
        for name in (
            "sparse_vegetation",
            "moderate_vegetation",
            "dense_vegetation",
        )
    )

    dense_area_m2 = areas["dense_vegetation"]

    return {
        "output_path": output_path,
        "class_counts": counts,
        "thresholds": thresholds,
        "pixel_area_m2": pixel_area_m2,
        "total_area_m2": total_area_m2,
        "total_area_hectares": total_area_m2 / 10000,
        "total_area_km2": total_area_m2 / 1000000,
        "vegetated_area_m2": vegetated_area_m2,
        "vegetated_area_hectares": vegetated_area_m2 / 10000,
        "vegetated_area_km2": vegetated_area_m2 / 1000000,
        "vegetation_coverage_percent": (
            vegetated_area_m2 / total_area_m2 * 100
            if total_area_m2 > 0 else 0
        ),
        "dense_vegetation_area_m2": dense_area_m2,
        "dense_vegetation_area_hectares": dense_area_m2 / 10000,
    }
