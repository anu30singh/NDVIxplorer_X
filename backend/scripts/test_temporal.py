import sys
from pathlib import Path

# Add the backend directory to Python's import path
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))


import tempfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from app.services.temporal import compare_ndvi


def create_test_raster(path: Path, value: float):
    data = np.full((10, 10), value, dtype=np.float32)

    profile = {
        "driver": "GTiff",
        "height": 10,
        "width": 10,
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": from_origin(77.0, 13.0, 0.001, 0.001),
        "nodata": -9999.0,
    }

    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)


def main():
    with tempfile.TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)

        earlier = temp / "earlier.tif"
        later = temp / "later.tif"
        output = temp / "ndvi_change.tif"

        create_test_raster(earlier, 0.30)
        create_test_raster(later, 0.50)

        result = compare_ndvi(
            str(earlier),
            str(later),
            str(output),
        )

        print("\nTemporal comparison result:")
        print(result)

        assert result["valid_pixels"] == 100
        assert abs(result["mean_ndvi_change"] - 0.20) < 0.0001
        assert result["vegetation_gain"]["pixels"] == 100
        assert result["vegetation_loss"]["pixels"] == 0
        assert result["stable"]["pixels"] == 0
        assert output.exists()

        print("\nSUCCESS: Temporal comparison test passed!")


if __name__ == "__main__":
    main()
