
from pathlib import Path
import argparse

import planetary_computer as pc
import rasterio
from pystac_client import Client


STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "sentinel-2-l2a"

# Approximate city-centre coordinates (longitude, latitude).
LOCATIONS = {
    "bengaluru": (77.5946, 12.9716),
    "delhi": (77.2090, 28.6139),
    "mumbai": (72.8777, 19.0760),
}

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def find_scene(city, start_date, end_date, cloud_cover):
    lon, lat = LOCATIONS[city]

    # Approximately 10 km x 10 km around the city centre.
    offset = 0.045

    bbox = [
        lon - offset,
        lat - offset,
        lon + offset,
        lat + offset,
    ]

    catalog = Client.open(STAC_URL)

    search = catalog.search(
        collections=[COLLECTION],
        bbox=bbox,
        datetime=f"{start_date}/{end_date}",
        query={
            "eo:cloud_cover": {"lt": cloud_cover}
        },
        max_items=50,
    )

    items = list(search.items())

    if not items:
        raise RuntimeError(
            f"No scenes found for {city}. "
            "Try a wider date range or higher cloud threshold."
        )

    # Prefer the least cloudy scene.
    items.sort(
        key=lambda item: item.properties.get(
            "eo:cloud_cover", 100
        )
    )

    item = items[0]

    print(f"\nSelected scene: {item.id}")
    print(
        "Acquisition date:",
        item.datetime.date() if item.datetime else "Unknown",
    )
    print(
        "Cloud cover:",
        item.properties.get("eo:cloud_cover"),
        "%",
    )

    return pc.sign(item)


def download_bands(item, output):
    red_url = item.assets["B04"].href
    nir_url = item.assets["B08"].href

    print("\nReading B04 (Red) and B08 (NIR)...")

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

        output.parent.mkdir(parents=True, exist_ok=True)

        with rasterio.open(output, "w", **profile) as dst:
            for _, window in red.block_windows(1):
                dst.write(
                    red.read(1, window=window), 1, window=window
                )
                dst.write(
                    nir.read(1, window=window), 2, window=window
                )

            dst.set_band_description(1, "Red_B04")
            dst.set_band_description(2, "NIR_B08")

    print(f"\nDataset saved successfully: {output}")


def main():
    parser = argparse.ArgumentParser(
        description="Download Sentinel-2 Red and NIR bands."
    )

    parser.add_argument(
        "--city",
        choices=LOCATIONS.keys(),
        required=True,
    )
    parser.add_argument(
        "--start",
        default="2026-11-01",
        help="Start date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--end",
        default="2026-12-01",
        help="End date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--cloud",
        type=float,
        default=20,
        help="Maximum cloud cover percentage",
    )

    args = parser.parse_args()

    output = DATA_DIR / f"sentinel2_{args.city}.tif"

    print(f"Searching Sentinel-2 imagery for {args.city}...")

    item = find_scene(
        args.city,
        args.start,
        args.end,
        args.cloud,
    )

    download_bands(item, output)


if __name__ == "__main__":
    main()
