
import shutil
import uuid
from pathlib import Path

import rasterio
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.services.raster import get_raster_metadata
from app.services.ndvi import calculate_ndvi
from app.services.classification import classify_vegetation
from app.services.statistics import calculate_statistics
from app.services.preview import generate_ndvi_preview
from app.services.classification_preview import (
    generate_classification_preview,
)
from app.services.boundary import clip_raster_to_boundary


router = APIRouter(prefix="/api/analysis", tags=["Analysis"])

STORAGE_DIR = Path("storage")
STORAGE_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/analyze")
def analyze_raster(
    file: UploadFile = File(...),
    red_band: int = Form(...),
    nir_band: int = Form(...),
    boundary_file: UploadFile | None = File(None),
):
    if not file.filename or not file.filename.lower().endswith((".tif", ".tiff")):
        raise HTTPException(
            status_code=400,
            detail="Only GeoTIFF files are supported",
        )

    if boundary_file and (
        not boundary_file.filename
        or not boundary_file.filename.lower().endswith((".geojson", ".json"))
    ):
        raise HTTPException(
            status_code=400,
            detail="Boundary must be a GeoJSON file",
        )

    job_id = str(uuid.uuid4())
    job_dir = STORAGE_DIR / job_id
    job_dir.mkdir(parents=True)

    input_path = job_dir / "input.tif"
    boundary_path = job_dir / "boundary.geojson"
    analysis_input_path = input_path

    clipped_path = job_dir / "clipped.tif"
    ndvi_path = job_dir / "ndvi.tif"
    classification_path = job_dir / "classification.tif"
    preview_path = job_dir / "ndvi_preview.png"
    classification_preview_path = job_dir / "classification_preview.png"

    try:
        # Save uploaded raster
        with input_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Extract original raster metadata
        metadata = get_raster_metadata(str(input_path))

        # Validate band selection
        if not (1 <= red_band <= metadata["band_count"]):
            raise ValueError("Invalid red band index")

        if not (1 <= nir_band <= metadata["band_count"]):
            raise ValueError("Invalid NIR band index")

        if red_band == nir_band:
            raise ValueError("Red and NIR bands must be different")

        # Optional study-area boundary clipping
        boundary_info = None

        if boundary_file is not None:
            with boundary_path.open("wb") as buffer:
                shutil.copyfileobj(boundary_file.file, buffer)

            boundary_info = clip_raster_to_boundary(
                str(input_path),
                str(boundary_path),
                str(clipped_path),
            )

            analysis_input_path = clipped_path

        # Calculate NDVI
        calculate_ndvi(
            str(analysis_input_path),
            str(ndvi_path),
            red_band,
            nir_band,
        )

        # Classify vegetation
        classification = classify_vegetation(
            str(ndvi_path),
            str(classification_path),
        )

        # Calculate statistics
        statistics = calculate_statistics(str(ndvi_path))

        # Generate NDVI preview
        preview = generate_ndvi_preview(
            str(ndvi_path),
            str(preview_path),
        )

        # Generate classification preview
        classification_preview = generate_classification_preview(
            str(classification_path),
            str(classification_preview_path),
        )

        return {
            "job_id": job_id,
            "metadata": metadata,
            "statistics": statistics,
            "classification": classification,
            "boundary": boundary_info,
            "preview": {
                "url": f"/api/analysis/{job_id}/preview",
                "bounds": preview["bounds"],
                "width": preview["width"],
                "height": preview["height"],
            },
            "classification_preview": {
                "url": f"/api/analysis/{job_id}/classification-preview",
                "width": classification_preview["width"],
                "height": classification_preview["height"],
            },
        }

    except (ValueError, rasterio.errors.RasterioError) as error:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(
            status_code=500,
            detail="Raster processing failed",
        )

    finally:
        file.file.close()

        if boundary_file is not None:
            boundary_file.file.close()


@router.get("/{job_id}/preview")
def get_ndvi_preview(job_id: str):

    job_dir = STORAGE_DIR / job_id
    ndvi_path = job_dir / "ndvi.tif"
    preview_path = job_dir / "ndvi_preview.png"

    if not ndvi_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Analysis result not found",
        )

    try:
        if not preview_path.is_file():
            generate_ndvi_preview(
                str(ndvi_path),
                str(preview_path),
            )

        return FileResponse(
            preview_path,
            media_type="image/png",
            filename="ndvi_preview.png",
        )

    except (ValueError, rasterio.errors.RasterioError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


@router.get("/{job_id}/classification-preview")
def get_classification_preview(job_id: str):

    job_dir = STORAGE_DIR / job_id
    classification_path = job_dir / "classification.tif"
    preview_path = job_dir / "classification_preview.png"

    if not classification_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Classification result not found",
        )

    try:
        if not preview_path.is_file():
            generate_classification_preview(
                str(classification_path),
                str(preview_path),
            )

        return FileResponse(
            preview_path,
            media_type="image/png",
            filename="classification_preview.png",
        )

    except (ValueError, rasterio.errors.RasterioError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )
