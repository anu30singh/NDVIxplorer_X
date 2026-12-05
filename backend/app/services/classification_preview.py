
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image


# Class colors: RGBA
CLASS_COLORS = {
    0: (100, 116, 139, 255),  # Non-vegetation
    1: (194, 151, 91, 255),   # Bare / very sparse
    2: (217, 190, 94, 255),   # Sparse vegetation
    3: (132, 184, 100, 255),  # Moderate vegetation
    4: (35, 130, 75, 255),    # Dense vegetation
}


def generate_classification_preview(
    input_path: str,
    output_path: str,
    max_size: int = 1024,
) -> dict:

    with rasterio.open(input_path) as src:

        scale = min(1.0, max_size / max(src.width, src.height))

        width = max(1, int(src.width * scale))
        height = max(1, int(src.height * scale))

        classes = src.read(
            1,
            out_shape=(height, width),
            masked=True,
            resampling=rasterio.enums.Resampling.nearest,
        )

        values = classes.data
        valid = ~np.ma.getmaskarray(classes)

        rgba = np.zeros((height, width, 4), dtype=np.uint8)

        for class_id, color in CLASS_COLORS.items():
            mask = valid & (values == class_id)
            rgba[mask] = color

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgba, mode="RGBA").save(output_path)

        return {
            "preview_path": output_path,
            "width": width,
            "height": height,
        }
