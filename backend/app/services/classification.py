import numpy as np
import rasterio


def classify_vegetation(
    input_path: str,
    output_path: str,
    thresholds: tuple = (0.0, 0.2, 0.4, 0.6),
) -> dict:

    with rasterio.open(input_path) as src:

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

                for name, class_id in zip(classes, range(5)):
                    counts[name] += int(np.count_nonzero(result == class_id))

    return {
        "output_path": output_path,
        "class_counts": counts,
        "thresholds": thresholds,
    }