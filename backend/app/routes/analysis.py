
import csv
import io
import json
import os
import shutil
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from rasterio.warp import transform as transform_coordinates

from app.auth import AuthContext, get_current_auth, require_csrf
from app.database import (
    DatabaseUnavailable,
    delete_analysis_record,
    get_analysis_owner,
    get_comparison_owner,
    list_analysis_records,
    save_analysis_record,
    save_comparison_record,
)
from app.services.temporal import compare_ndvi
from app.services.raster import get_raster_metadata
from app.services.classification import classify_vegetation
from app.services.statistics import calculate_statistics
from app.services.preview import (
    generate_change_preview,
    generate_ndvi_preview,
)
from app.services.classification_preview import generate_classification_preview
from app.services.analysis_job import process_analysis
from app.services.job_queue import (
    JobQueueUnavailable,
    enqueue_analysis,
    is_queue_enabled,
)


router = APIRouter(prefix="/api/analysis", tags=["Analysis"])

BACKEND_DIR = Path(__file__).resolve().parents[2]
STORAGE_DIR = Path(
    os.environ.get("NDVI_STORAGE_DIR", str(BACKEND_DIR / "storage"))
).expanduser().resolve()
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(512 * 1024 * 1024)))
MAX_BOUNDARY_BYTES = int(
    os.environ.get("MAX_BOUNDARY_BYTES", str(10 * 1024 * 1024))
)
MAX_RASTER_PIXELS = int(os.environ.get("MAX_RASTER_PIXELS", "150000000"))
STORAGE_DIR.mkdir(parents=True, exist_ok=True)


def _job_id(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid analysis job ID")


def _analysis_directory(job_id: str) -> Path:
    directory = (STORAGE_DIR / _job_id(job_id)).resolve()
    if directory.parent != STORAGE_DIR:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return directory


def _comparison_directory(comparison_id: str) -> Path:
    root_path = STORAGE_DIR / "comparisons"
    if root_path.is_symlink():
        raise HTTPException(status_code=404, detail="Comparison not found")
    root = root_path.resolve()
    if root.parent != STORAGE_DIR:
        raise HTTPException(status_code=404, detail="Comparison not found")
    directory = (root / comparison_id).resolve()
    if directory.parent != root:
        raise HTTPException(status_code=404, detail="Comparison not found")
    return directory


def _clean_filename(filename: str | None) -> str:
    name = Path((filename or "").replace("\\", "/")).name
    cleaned = "".join(
        character for character in name
        if character.isprintable() and character not in "\r\n"
    )
    return cleaned[:255] or "Uploaded raster"


def _spreadsheet_safe(value: str) -> str:
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def _public_metadata(record: dict) -> dict:
    metadata = record.get("metadata")
    if not isinstance(metadata, dict):
        return {}
    allowed_fields = {
        "filename",
        "width",
        "height",
        "band_count",
        "crs",
        "resolution",
        "driver",
        "dtype",
        "nodata",
    }
    return {
        key: (
            _clean_filename(value)
            if key == "filename"
            else value
        )
        for key, value in metadata.items()
        if key in allowed_fields
    }


def _save_upload(
    upload: UploadFile,
    destination: Path,
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> None:
    total = 0
    with destination.open("wb") as buffer:
        while chunk := upload.file.read(1024 * 1024):
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail="Upload exceeds the configured file size limit",
                )
            buffer.write(chunk)


def _load_analysis_record(job_id: str) -> dict:
    directory = _analysis_directory(job_id)
    record_path = directory / "analysis.json"
    if not record_path.is_file():
        raise HTTPException(status_code=404, detail="Analysis not found")
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="Analysis record is unavailable")
    if record.get("job_id") != job_id:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return record


def _require_completed_analysis(job_id: str) -> dict:
    record = _load_analysis_record(job_id)
    if record.get("status", "completed") != "completed":
        raise HTTPException(
            status_code=409,
            detail=(
                record.get("error")
                if record.get("status") == "failed"
                else "Analysis is still processing"
            ),
        )
    return record


def _require_analysis_owner(job_id: str, user_id: str) -> None:
    try:
        owner_id = get_analysis_owner(job_id)
    except DatabaseUnavailable:
        raise HTTPException(
            status_code=503,
            detail="Analysis ownership could not be verified",
        ) from None
    if owner_id != user_id:
        raise HTTPException(status_code=404, detail="Analysis not found")


def _require_comparison_owner(comparison_id: str, user_id: str) -> None:
    try:
        owner_id = get_comparison_owner(comparison_id)
    except DatabaseUnavailable:
        raise HTTPException(
            status_code=503,
            detail="Comparison ownership could not be verified",
        ) from None
    if owner_id != user_id:
        raise HTTPException(status_code=404, detail="Comparison not found")


def _history_records(user_id: str) -> list[dict]:
    analyses = []
    database_records = {
        record["job_id"]: record
        for record in list_analysis_records(user_id)
    }

    for job_dir in STORAGE_DIR.iterdir():
        if (
            not job_dir.is_dir()
            or job_dir.is_symlink()
            or job_dir.name == "comparisons"
        ):
            continue

        record_path = job_dir / "analysis.json"
        ndvi_path = job_dir / "ndvi.tif"
        if not record_path.is_file() or not ndvi_path.is_file():
            continue

        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
            job_id = str(uuid.UUID(record["job_id"]))
            if job_id != job_dir.name:
                continue
            stored_record = database_records.get(job_id)
            if not stored_record or stored_record.get("owner_id") != user_id:
                continue
            if stored_record.get("status") == "completed":
                record.update(stored_record)
            if record.get("status", "completed") != "completed":
                continue
            processed_at = record.get("processed_at") or datetime.fromtimestamp(
                job_dir.stat().st_mtime,
                tz=timezone.utc,
            ).isoformat()
            raw_statistics = record.get("statistics")
            raw_classification = record.get("classification")
            spatial = (
                raw_statistics.get("spatial")
                if isinstance(raw_statistics, dict)
                else None
            )
            statistics = {}
            if isinstance(raw_statistics, dict):
                if isinstance(raw_statistics.get("mean"), (int, float)):
                    statistics["mean"] = raw_statistics["mean"]
                if isinstance(spatial, dict):
                    statistics["spatial"] = {
                        "vegetation_coverage_percent": spatial.get(
                            "vegetation_coverage_percent"
                        )
                    }
            classification = {}
            if isinstance(raw_classification, dict):
                for key in (
                    "vegetation_coverage_percent",
                    "total_area_hectares",
                    "vegetated_area_hectares",
                ):
                    if key in raw_classification:
                        classification[key] = raw_classification[key]
            analyses.append({
                "job_id": job_id,
                "acquisition_date": record.get("acquisition_date"),
                "processed_at": processed_at,
                "source_filename": _clean_filename(
                    record.get("source_filename")
                ),
                "statistics": statistics,
                "classification": classification,
                "compare_ready": bool(
                    record.get("acquisition_date") and ndvi_path.is_file()
                ),
                "preview_url": f"/api/analysis/{job_id}/preview",
            })
        except (ValueError, KeyError, TypeError, OSError):
            continue

    analyses.sort(key=lambda item: item["processed_at"], reverse=True)
    return analyses


def _delete_related_comparisons(job_id: str) -> None:
    comparisons_dir = STORAGE_DIR / "comparisons"
    if not comparisons_dir.is_dir() or comparisons_dir.is_symlink():
        return
    for comparison_dir in comparisons_dir.iterdir():
        if not comparison_dir.is_dir() or comparison_dir.is_symlink():
            continue
        record_path = comparison_dir / "comparison.json"
        if record_path.is_symlink():
            continue
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if job_id in (
            record.get("earlier_job_id"),
            record.get("later_job_id"),
        ):
            shutil.rmtree(comparison_dir)


# --------------------------------------------------
# ANALYSIS HISTORY
# --------------------------------------------------

@router.get("/history")
def get_analysis_history(
    auth: AuthContext = Depends(get_current_auth),
):
    analyses = _history_records(auth.user_id)

    return {
        "total": len(analyses),
        "analyses": analyses,
    }


@router.get("/{job_id}")
def get_analysis(
    job_id: str,
    auth: AuthContext = Depends(get_current_auth),
):
    job_id = _job_id(job_id)
    _require_analysis_owner(job_id, auth.user_id)
    record = _load_analysis_record(job_id)
    status = record.get("status", "completed")
    if status != "completed":
        return {
            "job_id": job_id,
            "status": status,
            "error": record.get("error"),
        }
    job_dir = _analysis_directory(job_id)
    ndvi_path = job_dir / "ndvi.tif"
    classification_path = job_dir / "classification.tif"
    preview_path = job_dir / "ndvi_preview.png"
    classification_preview_path = job_dir / "classification_preview.png"

    if not ndvi_path.is_file():
        raise HTTPException(status_code=404, detail="Analysis result not found")

    try:
        metadata = record.get("metadata") or get_raster_metadata(str(ndvi_path))
        metadata["filename"] = _clean_filename(
            record.get("source_filename")
        )
        classification = record.get("classification")
        if (
            not isinstance(classification, dict)
            or not classification_path.is_file()
        ):
            classification = classify_vegetation(
                str(ndvi_path),
                str(classification_path),
            )
        classification.pop("output_path", None)
        statistics = record.get("statistics")
        if not isinstance(statistics, dict):
            statistics = calculate_statistics(
                str(ndvi_path),
                classification_path=str(classification_path),
            )

        preview = record.get("preview")
        if not isinstance(preview, dict):
            preview_data = generate_ndvi_preview(
                str(ndvi_path),
                str(preview_path),
            )
            preview = {
                "url": f"/api/analysis/{job_id}/preview",
                "bounds": preview_data["bounds"],
                "width": preview_data["width"],
                "height": preview_data["height"],
            }

        classification_preview = record.get("classification_preview")
        if not isinstance(classification_preview, dict):
            preview_data = generate_classification_preview(
                str(classification_path),
                str(classification_preview_path),
            )
            classification_preview = {
                "url": f"/api/analysis/{job_id}/classification-preview",
                "width": preview_data["width"],
                "height": preview_data["height"],
            }

        boundary = record.get("boundary")
        clipped_path = job_dir / "clipped.tif"
        if boundary is None and clipped_path.is_file():
            with rasterio.open(clipped_path) as clipped:
                boundary = {
                    "width": clipped.width,
                    "height": clipped.height,
                    "crs": str(clipped.crs) if clipped.crs else "",
                }

        record.update({
            "status": status,
            "metadata": metadata,
            "statistics": statistics,
            "classification": classification,
            "preview": preview,
            "classification_preview": classification_preview,
            "boundary": boundary,
        })
        (job_dir / "analysis.json").write_text(
            json.dumps(record, indent=2),
            encoding="utf-8",
        )
        save_analysis_record(record)
    except DatabaseUnavailable:
        raise HTTPException(
            status_code=503,
            detail="Analysis metadata store is unavailable. Please try again.",
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except rasterio.errors.RasterioError:
        raise HTTPException(
            status_code=400,
            detail="The saved analysis could not be read",
        )

    return {
        "job_id": job_id,
        "status": "completed",
        "error": None,
        "acquisition_date": record.get("acquisition_date"),
        "processed_at": record.get("processed_at"),
        "source_filename": _clean_filename(record.get("source_filename")),
        "metadata": _public_metadata(record),
        "statistics": statistics,
        "classification": classification,
        "boundary": boundary,
        "preview": preview,
        "classification_preview": classification_preview,
        "preview_url": f"/api/analysis/{job_id}/preview",
        "classification_preview_url": f"/api/analysis/{job_id}/classification-preview",
    }


@router.get("/{job_id}/download")
def download_analysis(
    job_id: str,
    asset: str = Query("ndvi"),
    auth: AuthContext = Depends(get_current_auth),
):
    job_id = _job_id(job_id)
    _require_analysis_owner(job_id, auth.user_id)
    _require_completed_analysis(job_id)
    assets = {
        "ndvi": ("ndvi.tif", "ndvi.tif"),
        "classification": ("classification.tif", "classification.tif"),
    }
    if asset not in assets:
        raise HTTPException(
            status_code=400,
            detail="Asset must be 'ndvi' or 'classification'",
        )
    filename, download_name = assets[asset]
    path = _analysis_directory(job_id) / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Requested result not found")
    return FileResponse(
        path,
        media_type="image/tiff",
        filename=download_name,
    )


@router.get("/{job_id}/report")
def download_analysis_report(
    job_id: str,
    auth: AuthContext = Depends(get_current_auth),
):
    job_id = _job_id(job_id)
    _require_analysis_owner(job_id, auth.user_id)
    record = _require_completed_analysis(job_id)
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Metric", "Value", "Unit"])
    writer.writerow(["Analysis ID", record["job_id"], ""])
    writer.writerow([
        "Source filename",
        _spreadsheet_safe(_clean_filename(record.get("source_filename"))),
        "",
    ])
    writer.writerow(["Acquisition date", record.get("acquisition_date") or "", ""])

    statistics = record.get("statistics") or {}
    for key, label in (
        ("mean", "Mean NDVI"),
        ("minimum", "Minimum NDVI"),
        ("maximum", "Maximum NDVI"),
        ("standard_deviation", "NDVI standard deviation"),
        ("valid_pixels", "Valid pixels"),
    ):
        if key in statistics:
            writer.writerow([label, statistics[key], ""])

    spatial = statistics.get("spatial") or {}
    for key, label, unit in (
        ("total_area_hectares", "Study area", "hectares"),
        ("vegetated_area_hectares", "Vegetated area", "hectares"),
        ("vegetation_coverage_percent", "Vegetation coverage", "%"),
        ("dense_vegetation_area_hectares", "Dense vegetation area", "hectares"),
    ):
        if key in spatial:
            writer.writerow([label, spatial[key], unit])
    classes = spatial.get("classes", {})
    if isinstance(classes, dict):
        for class_name, class_data in classes.items():
            if not isinstance(class_data, dict):
                continue
            writer.writerow([
                f"Class: {class_name}",
                class_data.get("area_hectares", ""),
                "hectares",
            ])
            writer.writerow([
                f"{class_name} share",
                class_data.get("percentage", ""),
                "%",
            ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="ndvi-report-{record["job_id"]}.csv"'
            )
        },
    )


@router.delete("/{job_id}", status_code=204)
def delete_analysis(
    job_id: str,
    auth: AuthContext = Depends(require_csrf),
):
    job_id = _job_id(job_id)
    _require_analysis_owner(job_id, auth.user_id)
    directory = _analysis_directory(job_id)
    if not directory.is_dir() or not (directory / "analysis.json").is_file():
        raise HTTPException(status_code=404, detail="Analysis not found")
    try:
        deleted = delete_analysis_record(job_id, auth.user_id)
    except DatabaseUnavailable:
        raise HTTPException(
            status_code=503,
            detail="Analysis metadata store is unavailable. Please try again.",
        )
    if not deleted:
        raise HTTPException(status_code=404, detail="Analysis not found")
    _delete_related_comparisons(job_id)
    shutil.rmtree(directory)
    return None


@router.get("/{job_id}/boundary")
def get_analysis_boundary(
    job_id: str,
    auth: AuthContext = Depends(get_current_auth),
):
    job_id = _job_id(job_id)
    _require_analysis_owner(job_id, auth.user_id)
    _require_completed_analysis(job_id)
    boundary_path = _analysis_directory(job_id) / "boundary.geojson"
    if not boundary_path.is_file():
        raise HTTPException(status_code=404, detail="Study boundary not found")
    try:
        boundary = json.loads(boundary_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="Study boundary is unavailable")

    geometry = boundary.get("geometry") if boundary.get("type") == "Feature" else None
    if boundary.get("type") in ("Polygon", "MultiPolygon"):
        geometries = [boundary]
    elif geometry and geometry.get("type") in ("Polygon", "MultiPolygon"):
        geometries = [geometry]
    elif boundary.get("type") == "FeatureCollection":
        geometries = [
            feature.get("geometry")
            for feature in boundary.get("features", [])
            if isinstance(feature, dict)
            and isinstance(feature.get("geometry"), dict)
            and feature["geometry"].get("type") in ("Polygon", "MultiPolygon")
        ]
    else:
        geometries = []

    if not geometries:
        raise HTTPException(status_code=422, detail="No polygon boundary available")
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {}, "geometry": item}
            for item in geometries
        ],
    }


@router.get("/{job_id}/pixel")
def get_pixel_value(
    job_id: str,
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    auth: AuthContext = Depends(get_current_auth),
):
    job_id = _job_id(job_id)
    _require_analysis_owner(job_id, auth.user_id)
    _require_completed_analysis(job_id)
    job_dir = _analysis_directory(job_id)
    ndvi_path = job_dir / "ndvi.tif"
    if not ndvi_path.is_file():
        raise HTTPException(status_code=404, detail="Analysis result not found")

    with rasterio.open(ndvi_path) as source:
        if source.crs is None:
            raise HTTPException(
                status_code=422,
                detail="Pixel inspection requires a raster coordinate system",
            )
        x_values, y_values = transform_coordinates(
            "EPSG:4326",
            source.crs,
            [longitude],
            [latitude],
        )
        row, column = source.index(x_values[0], y_values[0])
        if not (0 <= row < source.height and 0 <= column < source.width):
            raise HTTPException(
                status_code=404,
                detail="Selected location is outside the analysis area",
            )
        value = source.read(
            1,
            window=((row, row + 1), (column, column + 1)),
            masked=True,
        )[0, 0]
        ndvi_value = None if np.ma.is_masked(value) else float(value)

    if ndvi_value is None:
        class_name = None
    elif ndvi_value < 0:
        class_name = "water_or_non_vegetation"
    elif ndvi_value < 0.2:
        class_name = "bare_or_very_sparse"
    elif ndvi_value < 0.4:
        class_name = "sparse_vegetation"
    elif ndvi_value < 0.6:
        class_name = "moderate_vegetation"
    else:
        class_name = "dense_vegetation"

    return {
        "latitude": latitude,
        "longitude": longitude,
        "ndvi": ndvi_value,
        "vegetation_class": class_name,
    }


# --------------------------------------------------
# TEMPORAL COMPARISON
# --------------------------------------------------

@router.post("/compare")
def compare_analyses(
    earlier_job_id: str = Form(...),
    later_job_id: str = Form(...),
    auth: AuthContext = Depends(require_csrf),
):
    # Validate job IDs
    try:
        earlier_id = str(uuid.UUID(earlier_job_id))
        later_id = str(uuid.UUID(later_job_id))
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid analysis job ID",
        )

    if earlier_id == later_id:
        raise HTTPException(
            status_code=400,
            detail="Please select two different analyses",
        )

    _require_analysis_owner(earlier_id, auth.user_id)
    _require_analysis_owner(later_id, auth.user_id)
    earlier_dir = _analysis_directory(earlier_id)
    later_dir = _analysis_directory(later_id)

    earlier_record_path = earlier_dir / "analysis.json"
    later_record_path = later_dir / "analysis.json"

    if not earlier_record_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Earlier analysis not found",
        )

    if not later_record_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Later analysis not found",
        )

    try:
        earlier_record = json.loads(
            earlier_record_path.read_text(encoding="utf-8")
        )
        later_record = json.loads(
            later_record_path.read_text(encoding="utf-8")
        )

        earlier_date = date.fromisoformat(
            earlier_record["acquisition_date"]
        )
        later_date = date.fromisoformat(
            later_record["acquisition_date"]
        )

    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Both analyses must have valid acquisition dates",
        )

    if earlier_date >= later_date:
        raise HTTPException(
            status_code=400,
            detail="Earlier analysis date must precede later analysis date",
        )

    earlier_ndvi = earlier_dir / "ndvi.tif"
    later_ndvi = later_dir / "ndvi.tif"

    if not earlier_ndvi.is_file() or not later_ndvi.is_file():
        raise HTTPException(
            status_code=404,
            detail="NDVI raster missing from one or both analyses",
        )

    comparison_id = str(uuid.uuid4())
    comparison_dir = _comparison_directory(comparison_id)
    comparison_dir.mkdir(parents=True, exist_ok=True)

    output_path = comparison_dir / "ndvi_change.tif"
    preview_path = comparison_dir / "change_preview.png"

    try:
        # Calculate pixel-wise NDVI change
        result = compare_ndvi(
            str(earlier_ndvi),
            str(later_ndvi),
            str(output_path),
        )

        # Generate map preview
        preview = generate_change_preview(
            str(output_path),
            str(preview_path),
        )

        # Do not expose the server's local filesystem path
        result.pop("output_path", None)
        preview.pop("preview_path", None)
        comparison_record = {
            "comparison_id": comparison_id,
            "earlier_job_id": earlier_id,
            "later_job_id": later_id,
            "owner_id": auth.user_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "results": result,
        }
        (comparison_dir / "comparison.json").write_text(
            json.dumps(comparison_record, indent=2),
            encoding="utf-8",
        )
        save_comparison_record(comparison_record)

        return {
            "comparison_id": comparison_id,
            "earlier": {
                "job_id": earlier_id,
                "acquisition_date": earlier_date.isoformat(),
            },
            "later": {
                "job_id": later_id,
                "acquisition_date": later_date.isoformat(),
            },
            "results": result,
            "preview": {
                "url": (
                    f"/api/analysis/comparisons/"
                    f"{comparison_id}/preview"
                ),
                "bounds": preview["bounds"],
                "width": preview["width"],
                "height": preview["height"],
            },
        }

    except DatabaseUnavailable:
        shutil.rmtree(comparison_dir, ignore_errors=True)
        raise HTTPException(
            status_code=503,
            detail="Comparison metadata store is unavailable. Please try again.",
        )

    except ValueError as error:
        shutil.rmtree(comparison_dir, ignore_errors=True)
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except rasterio.errors.RasterioError:
        shutil.rmtree(comparison_dir, ignore_errors=True)
        raise HTTPException(
            status_code=400,
            detail="The raster comparison could not be completed",
        )

    except Exception:
        shutil.rmtree(comparison_dir, ignore_errors=True)
        raise HTTPException(
            status_code=500,
            detail="Temporal comparison failed",
        )


# --------------------------------------------------
# COMPARISON PREVIEW
# --------------------------------------------------

@router.get("/comparisons/{comparison_id}/preview")
def get_comparison_preview(
    comparison_id: str,
    auth: AuthContext = Depends(get_current_auth),
):

    try:
        comparison_id = str(uuid.UUID(comparison_id))
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid comparison ID",
        )

    _require_comparison_owner(comparison_id, auth.user_id)
    comparison_dir = _comparison_directory(comparison_id)
    preview_path = comparison_dir / "change_preview.png"

    if not preview_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Comparison preview not found",
        )

    return FileResponse(
        preview_path,
        media_type="image/png",
        filename="change_preview.png",
    )


# --------------------------------------------------
# RASTER ANALYSIS
# --------------------------------------------------

@router.post("/analyze")
def analyze_raster(
    file: UploadFile = File(...),
    red_band: int = Form(...),
    nir_band: int = Form(...),
    boundary_file: UploadFile | None = File(None),
    acquisition_date: date | None = Form(None),
    auth: AuthContext = Depends(require_csrf),
):

    if not file.filename or not file.filename.lower().endswith(
        (".tif", ".tiff")
    ):
        raise HTTPException(
            status_code=400,
            detail="Only GeoTIFF files are supported",
        )

    if boundary_file and (
        not boundary_file.filename
        or not boundary_file.filename.lower().endswith(
            (".geojson", ".json")
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="Boundary must be a GeoJSON file",
        )

    safe_filename = _clean_filename(file.filename)
    job_id = str(uuid.uuid4())
    job_dir = STORAGE_DIR / job_id
    job_dir.mkdir(parents=True)

    input_path = job_dir / "input.tif"
    boundary_path = job_dir / "boundary.geojson"
    try:
        # Save uploaded raster
        _save_upload(file, input_path)

        # Extract original raster metadata
        metadata = get_raster_metadata(str(input_path))
        metadata["filename"] = safe_filename
        if metadata["driver"] != "GTiff":
            raise ValueError("The uploaded file is not a valid GeoTIFF")
        if metadata["width"] * metadata["height"] > MAX_RASTER_PIXELS:
            raise HTTPException(
                status_code=413,
                detail="Raster dimensions exceed the configured processing limit",
            )

        # Validate band selection
        if not (1 <= red_band <= metadata["band_count"]):
            raise ValueError("Invalid red band index")

        if not (1 <= nir_band <= metadata["band_count"]):
            raise ValueError("Invalid NIR band index")

        if red_band == nir_band:
            raise ValueError("Red and NIR bands must be different")

        if boundary_file is not None:
            _save_upload(
                boundary_file,
                boundary_path,
                max_bytes=MAX_BOUNDARY_BYTES,
            )

        analysis_record = {
            "job_id": job_id,
            "owner_id": auth.user_id,
            "status": "queued" if is_queue_enabled() else "processing",
            "acquisition_date": (
                acquisition_date.isoformat()
                if acquisition_date
                else None
            ),
            "processed_at": None,
            "source_filename": safe_filename,
            "metadata": metadata,
        }
        (job_dir / "analysis.json").write_text(
            json.dumps(analysis_record, indent=2),
            encoding="utf-8",
        )
        (job_dir / "job-config.json").write_text(
            json.dumps({
                "red_band": red_band,
                "nir_band": nir_band,
            }),
            encoding="utf-8",
        )
        try:
            save_analysis_record(analysis_record)
        except DatabaseUnavailable:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(
                status_code=503,
                detail="Analysis metadata store is unavailable. Please try again.",
            )

        if is_queue_enabled():
            try:
                enqueue_analysis(STORAGE_DIR, job_id)
            except JobQueueUnavailable:
                delete_analysis_record(job_id, auth.user_id)
                shutil.rmtree(job_dir, ignore_errors=True)
                raise HTTPException(
                    status_code=503,
                    detail="Analysis queue is unavailable. Please try again later.",
                )
            return JSONResponse(
                status_code=202,
                content={"job_id": job_id, "status": "queued"},
            )

        return process_analysis(STORAGE_DIR, job_id)

    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise

    except DatabaseUnavailable:
        raise HTTPException(
            status_code=503,
            detail="Analysis metadata store is unavailable. Please try again.",
        )

    except ValueError as error:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except rasterio.errors.RasterioError:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(
            status_code=400,
            detail="The uploaded raster could not be read or processed",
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


# --------------------------------------------------
# NDVI PREVIEW
# --------------------------------------------------

@router.get("/{job_id}/preview")
def get_ndvi_preview(
    job_id: str,
    auth: AuthContext = Depends(get_current_auth),
):

    job_id = _job_id(job_id)
    _require_analysis_owner(job_id, auth.user_id)
    _require_completed_analysis(job_id)
    job_dir = _analysis_directory(job_id)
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

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )
    except rasterio.errors.RasterioError:
        raise HTTPException(
            status_code=400,
            detail="The preview could not be generated",
        )


# --------------------------------------------------
# CLASSIFICATION PREVIEW
# --------------------------------------------------

@router.get("/{job_id}/classification-preview")
def get_classification_preview(
    job_id: str,
    auth: AuthContext = Depends(get_current_auth),
):

    job_id = _job_id(job_id)
    _require_analysis_owner(job_id, auth.user_id)
    _require_completed_analysis(job_id)
    job_dir = _analysis_directory(job_id)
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

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )
    except rasterio.errors.RasterioError:
        raise HTTPException(
            status_code=400,
            detail="The classification preview could not be generated",
        )
