import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

import rasterio

from app.database import DatabaseUnavailable, save_analysis_record
from app.services.boundary import clip_raster_to_boundary
from app.services.classification import classify_vegetation
from app.services.classification_preview import generate_classification_preview
from app.services.ndvi import calculate_ndvi
from app.services.preview import generate_ndvi_preview
from app.services.raster import get_raster_metadata
from app.services.statistics import calculate_statistics

logger = logging.getLogger(__name__)


def _write_record(path: Path, record: dict) -> None:
    temporary_path = path.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps(record, indent=2),
        encoding="utf-8",
    )
    temporary_path.replace(path)


def process_analysis(storage_dir: Path, job_id: str) -> dict:
    try:
        normalized_id = str(uuid.UUID(job_id))
    except ValueError as error:
        raise ValueError("Invalid analysis job ID") from error

    job_dir = (storage_dir / normalized_id).resolve()
    if job_dir.parent != storage_dir.resolve():
        raise ValueError("Analysis not found")

    record_path = job_dir / "analysis.json"
    config_path = job_dir / "job-config.json"
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("Analysis job data is unavailable") from error

    record["status"] = "processing"
    record.pop("error", None)
    _write_record(record_path, record)

    try:
        input_path = job_dir / "input.tif"
        metadata = get_raster_metadata(str(input_path))
        metadata["filename"] = record.get(
            "source_filename",
            metadata["filename"],
        )
        red_band = config["red_band"]
        nir_band = config["nir_band"]
        if not (1 <= red_band <= metadata["band_count"]):
            raise ValueError("Invalid red band index")
        if not (1 <= nir_band <= metadata["band_count"]):
            raise ValueError("Invalid NIR band index")
        if red_band == nir_band:
            raise ValueError("Red and NIR bands must be different")

        analysis_input_path = input_path
        boundary_info = None
        boundary_path = job_dir / "boundary.geojson"
        clipped_path = job_dir / "clipped.tif"
        if boundary_path.is_file():
            boundary_info = clip_raster_to_boundary(
                str(input_path),
                str(boundary_path),
                str(clipped_path),
            )
            boundary_info.pop("output_path", None)
            analysis_input_path = clipped_path

        ndvi_path = job_dir / "ndvi.tif"
        classification_path = job_dir / "classification.tif"
        preview_path = job_dir / "ndvi_preview.png"
        classification_preview_path = job_dir / "classification_preview.png"

        calculate_ndvi(
            str(analysis_input_path),
            str(ndvi_path),
            red_band,
            nir_band,
        )
        classification = classify_vegetation(
            str(ndvi_path),
            str(classification_path),
        )
        classification.pop("output_path", None)
        statistics = calculate_statistics(
            str(ndvi_path),
            classification_path=str(classification_path),
        )
        preview = generate_ndvi_preview(str(ndvi_path), str(preview_path))
        classification_preview = generate_classification_preview(
            str(classification_path),
            str(classification_preview_path),
        )

        record.update({
            "status": "completed",
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "metadata": metadata,
            "statistics": statistics,
            "classification": classification,
            "boundary": boundary_info,
            "preview": {
                "url": f"/api/analysis/{normalized_id}/preview",
                "bounds": preview["bounds"],
                "width": preview["width"],
                "height": preview["height"],
            },
            "classification_preview": {
                "url": (
                    f"/api/analysis/{normalized_id}/classification-preview"
                ),
                "width": classification_preview["width"],
                "height": classification_preview["height"],
            },
            "error": None,
        })
        _write_record(record_path, record)
        try:
            save_analysis_record(record)
        except DatabaseUnavailable:
            record.update({
                "status": "failed",
                "error": "Analysis metadata could not be saved to PostgreSQL",
            })
            _write_record(record_path, record)
            raise

        return {
            "job_id": normalized_id,
            "status": "completed",
            "acquisition_date": record.get("acquisition_date"),
            "metadata": metadata,
            "statistics": statistics,
            "classification": classification,
            "boundary": boundary_info,
            "preview": {
                "url": f"/api/analysis/{normalized_id}/preview",
                "bounds": preview["bounds"],
                "width": preview["width"],
                "height": preview["height"],
            },
            "classification_preview": {
                "url": (
                    f"/api/analysis/{normalized_id}/classification-preview"
                ),
                "width": classification_preview["width"],
                "height": classification_preview["height"],
            },
        }
    except DatabaseUnavailable:
        raise
    except ValueError as error:
        record.update({"status": "failed", "error": str(error)})
        _write_record(record_path, record)
        raise
    except rasterio.errors.RasterioError as error:
        record.update({
            "status": "failed",
            "error": "The uploaded raster could not be read or processed",
        })
        _write_record(record_path, record)
        raise ValueError(record["error"]) from error
    except Exception as error:
        record.update({"status": "failed", "error": "Raster processing failed"})
        _write_record(record_path, record)
        raise RuntimeError(record["error"]) from error


def process_queued_analysis(storage_dir: str, job_id: str) -> dict:
    try:
        return process_analysis(Path(storage_dir), job_id)
    except Exception:
        try:
            normalized_id = str(uuid.UUID(job_id))
            root = Path(storage_dir).resolve()
            job_dir = (root / normalized_id).resolve()
            if job_dir.parent != root:
                raise ValueError("Invalid job directory")
            record_path = job_dir / "analysis.json"
            record = json.loads(record_path.read_text(encoding="utf-8"))
            record.update({
                "status": "failed",
                "error": record.get("error") or "Raster processing failed",
            })
            _write_record(record_path, record)
        except (OSError, ValueError, json.JSONDecodeError):
            logger.error("Could not persist failed analysis job status")
        return {"job_id": job_id, "status": "failed"}
