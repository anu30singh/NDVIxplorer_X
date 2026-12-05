
from pathlib import Path

import pystac
import planetary_computer as pc
import rasterio


ITEM_URL = (
    "https://planetarycomputer.microsoft.com/api/stac/v1/"
    "collections/sentinel-2-l2a/items/"
    "S2C_MSIL2A_20261123T051121_R019_T43PHQ_20261123T095510"
)

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "sentinel2_bengaluru.tif"


def main():
    print("Loading Sentinel-2 scene...")

    item = pystac.Item.from_file(ITEM_URL)
    item = pc.sign(item)

    red_url = item.assets["B04"].href
    nir_url = item.assets["B08"].href

    print("Reading B04 (Red) and B08 (NIR)...")

    with rasterio.open(red_url) as red, rasterio.open(nir_url) as nir:

        if (
            red.width != nir.width
            or red.height != nir.height
            or red.crs != nir.crs
            or red.transform != nir.transform
        ):
            raise ValueError("Bands are not aligned")

        profile = red.profile.copy()
        profile.update(
            driver="GTiff",
            count=2,
            compress="deflate",
            predictor=2,
        )

        OUTPUT.parent.mkdir(parents=True, exist_ok=True)

        with rasterio.open(OUTPUT, "w", **profile) as dst:
            for _, window in red.block_windows(1):
                dst.write(red.read(1, window=window), 1, window=window)
                dst.write(nir.read(1, window=window), 2, window=window)

            dst.set_band_description(1, "Red_B04")
            dst.set_band_description(2, "NIR_B08")

    print(f"\nDataset saved successfully: {OUTPUT}")


if __name__ == "__main__":
    main()
