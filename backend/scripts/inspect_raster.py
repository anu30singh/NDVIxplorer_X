import rasterio
from rasterio.windows import Window
from pathlib import Path

source = Path("data/sentinel2_bengaluru.tif")
output = Path("data/sentinel2_test.tif")

with rasterio.open(source) as src:
    width = 2048
    height = 2048

    window = Window(4000, 4000, width, height)

    profile = src.profile.copy()
    profile.update(
        width=width,
        height=height,
        transform=rasterio.windows.transform(window, src.transform),
        compress="deflate",
    )

    with rasterio.open(output, "w", **profile) as dst:
        for band in (1, 2):
            dst.write(src.read(band, window=window), band)
            dst.write_mask(src.dataset_mask(window=window))

print(f"Test raster created: {output}")