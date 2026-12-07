
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling


NODATA = -9999.0


def compare_ndvi(
    earlier_path: str,
    later_path: str,
    output_path: str,
    change_threshold: float = 0.05,
) -> dict:
    """
    Compare two NDVI rasters.

    The later raster is reprojected and aligned to the earlier
    raster's grid before pixel-level comparison.

    Positive change = NDVI increase.
    Negative change = NDVI decrease.
    """

    earlier_path = Path(earlier_path)
    later_path = Path(later_path)
    output_path = Path(output_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    aligned_path = output_path.with_name(
        f"{output_path.stem}_aligned.tif"
    )

    total = 0
    total_change = 0.0
    gain_count = 0
    loss_count = 0
    stable_count = 0

    try:
        with rasterio.open(earlier_path) as earlier, \
             rasterio.open(later_path) as later:

            if earlier.crs is None or later.crs is None:
                raise ValueError("Both NDVI rasters must have a CRS")

            # Use the earlier raster as the reference grid.
            aligned_profile = earlier.profile.copy()
            aligned_profile.update(
                count=1,
                dtype="float32",
                nodata=NODATA,
                compress="deflate",
            )

            # Align the later raster to the earlier raster.
            with rasterio.open(
                aligned_path, "w", **aligned_profile
            ) as aligned:

                reproject(
                    source=rasterio.band(later, 1),
                    destination=rasterio.band(aligned, 1),
                    src_transform=later.transform,
                    src_crs=later.crs,
                    src_nodata=later.nodata,
                    dst_transform=earlier.transform,
                    dst_crs=earlier.crs,
                    dst_nodata=NODATA,
                    resampling=Resampling.bilinear,
                    init_dest_nodata=True,
                )

            # Calculate pixel-level NDVI difference.
            output_profile = earlier.profile.copy()
            output_profile.update(
                count=1,
                dtype="float32",
                nodata=NODATA,
                compress="deflate",
            )

            with rasterio.open(aligned_path) as aligned, \
                 rasterio.open(
                     output_path, "w", **output_profile
                 ) as output:

                for _, window in earlier.block_windows(1):

                    earlier_data = earlier.read(
                        1, window=window, masked=True
                    )

                    later_data = aligned.read(
                        1, window=window, masked=True
                    )

                    valid = (
                        ~np.ma.getmaskarray(earlier_data)
                        & ~np.ma.getmaskarray(later_data)
                        & np.isfinite(earlier_data.data)
                        & np.isfinite(later_data.data)
                    )

                    change = np.full(
                        earlier_data.shape,
                        NODATA,
                        dtype=np.float32,
                    )

                    np.subtract(
                        later_data.data,
                        earlier_data.data,
                        out=change,
                        where=valid,
                    )

                    output.write(change, 1, window=window)

                    valid_changes = change[valid]

                    if valid_changes.size == 0:
                        continue

                    total += valid_changes.size
                    total_change += float(valid_changes.sum())

                    gain_count += int(
                        np.count_nonzero(
                            valid_changes > change_threshold
                        )
                    )

                    loss_count += int(
                        np.count_nonzero(
                            valid_changes < -change_threshold
                        )
                    )

                    stable_count += int(
                        np.count_nonzero(
                            np.abs(valid_changes) <= change_threshold
                        )
                    )

        if total == 0:
            raise ValueError(
                "The two NDVI rasters have no overlapping valid pixels"
            )

        return {
            "output_path": str(output_path),
            "valid_pixels": total,
            "mean_ndvi_change": total_change / total,
            "change_threshold": change_threshold,
            "vegetation_gain": {
                "pixels": gain_count,
                "percentage": gain_count / total * 100,
            },
            "vegetation_loss": {
                "pixels": loss_count,
                "percentage": loss_count / total * 100,
            },
            "stable": {
                "pixels": stable_count,
                "percentage": stable_count / total * 100,
            },
        }

    finally:
        if aligned_path.exists():
            aligned_path.unlink()
