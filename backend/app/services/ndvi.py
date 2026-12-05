import numpy as np
import rasterio


def calculate_ndvi(
    input_path: str,
    output_path: str,
    red_band: int,
    nir_band: int,
) -> dict:

    with rasterio.open(input_path) as src:

        if not (1 <= red_band <= src.count):
            raise ValueError("Invalid red band index")

        if not (1 <= nir_band <= src.count):
            raise ValueError("Invalid NIR band index")

        profile = src.profile.copy()
        profile.update(
            count=1,
            dtype="float32",
            nodata=-9999.0,
            compress="deflate",
        )

        valid_pixels = 0

        with rasterio.open(output_path, "w", **profile) as dst:

            for _, window in src.block_windows(red_band):

                red = src.read(
                    red_band, window=window, masked=True
                ).astype(np.float32)

                nir = src.read(
                    nir_band, window=window, masked=True
                ).astype(np.float32)

                denominator = nir + red

                valid_mask = (
                    ~np.ma.getmaskarray(red)
                    & ~np.ma.getmaskarray(nir)
                    & np.isfinite(red.data)
                    & np.isfinite(nir.data)
                    & (denominator.data != 0)
                )

                ndvi = np.full(
                    red.shape, -9999.0, dtype=np.float32
                )

                np.divide(
                    nir.data - red.data,
                    denominator.data,
                    out=ndvi,
                    where=valid_mask,
                )

                dst.write(ndvi, 1, window=window)
                valid_pixels += int(np.count_nonzero(valid_mask))

    return {
        "output_path": output_path,
        "valid_pixels": valid_pixels,
    }
    
    #TThis function calculates the Normalized Difference Vegetation Index (NDVI) from a raster file. It takes the input raster file path, output raster file path, and the indices of the red and near-infrared (NIR) bands as parameters. The function reads the specified bands, computes the NDVI using the formula (NIR - Red) / (NIR + Red), and writes the result to a new raster file. It also counts the number of valid pixels used in the calculation and returns this information in a dictionary format.