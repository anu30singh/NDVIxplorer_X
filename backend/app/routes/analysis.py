import shutil
import uuid
from pathlib import Path

import rasterio
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.services.raster import get_raster_metadata
from app.services.ndvi import calculate_ndvi
from app.services.classification import classify_vegetation
from app.services.statistics import calculate_statistics


router = APIRouter(prefix="/api/analysis", tags=["Analysis"])

STORAGE_DIR = Path("storage")
STORAGE_DIR.mkdir(exist_ok=True)


@router.post("/analyze")
def analyze_raster(
    file: UploadFile = File(...),
    red_band: int = Form(...),
    nir_band: int = Form(...),
):
    if not file.filename.lower().endswith((".tif", ".tiff")):
        raise HTTPException(
            status_code=400,
            detail="Only GeoTIFF files are supported",
        )

    job_id = str(uuid.uuid4())
    job_dir = STORAGE_DIR / job_id
    job_dir.mkdir(parents=True)

    input_path = job_dir / "input.tif"
    ndvi_path = job_dir / "ndvi.tif"
    classification_path = job_dir / "classification.tif"

    try:
        with input_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        metadata = get_raster_metadata(str(input_path))

        if not (1 <= red_band <= metadata["band_count"]):
            raise ValueError("Invalid red band index")

        if not (1 <= nir_band <= metadata["band_count"]):
            raise ValueError("Invalid NIR band index")

        calculate_ndvi(
            str(input_path),
            str(ndvi_path),
            red_band,
            nir_band,
        )

        classification = classify_vegetation(
            str(ndvi_path),
            str(classification_path),
        )

        statistics = calculate_statistics(str(ndvi_path))

        return {
            "job_id": job_id,
            "metadata": metadata,
            "statistics": statistics,
            "classification": classification,
        }

    except (ValueError, rasterio.errors.RasterioError) as error:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(error))

    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(
            status_code=500,
            detail="Raster processing failed",
        )

    finally:
        file.file.close()