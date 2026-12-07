import json
import sys
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.auth import AuthContext
from app.routes import analysis as analysis_routes
from app.routes import dashboard as dashboard_routes
from app.services.analysis_job import process_analysis

TEST_AUTH = AuthContext(
    user_id="test-user",
    email="test@example.com",
    token_hash="test-token",
    csrf_token="test-csrf",
)


def create_job(storage_dir: Path, red_band: int = 1, nir_band: int = 2) -> str:
    job_id = str(uuid.uuid4())
    job_dir = storage_dir / job_id
    job_dir.mkdir(parents=True)

    profile = {
        "driver": "GTiff",
        "height": 2,
        "width": 2,
        "count": 2,
        "dtype": "float32",
        "crs": "EPSG:32643",
        "transform": from_origin(500000, 1500000, 10, 10),
        "nodata": -9999.0,
    }
    with rasterio.open(job_dir / "input.tif", "w", **profile) as output:
        output.write(np.ones((2, 2), dtype=np.float32), 1)
        output.write(np.full((2, 2), 3, dtype=np.float32), 2)

    (job_dir / "analysis.json").write_text(
        json.dumps({
            "job_id": job_id,
            "owner_id": TEST_AUTH.user_id,
            "status": "queued",
            "source_filename": "sample.tif",
            "acquisition_date": "2025-01-01",
        }),
        encoding="utf-8",
    )
    (job_dir / "job-config.json").write_text(
        json.dumps({"red_band": red_band, "nir_band": nir_band}),
        encoding="utf-8",
    )
    return job_id


def test_process_analysis_saves_results_without_local_paths() -> None:
    with tempfile.TemporaryDirectory() as temporary_directory:
        storage_dir = Path(temporary_directory)
        job_id = create_job(storage_dir)
        with patch("app.services.analysis_job.save_analysis_record"):
            result = process_analysis(storage_dir, job_id)

        assert result["status"] == "completed"
        assert result["statistics"]["valid_pixels"] == 4
        assert abs(result["statistics"]["mean"] - 0.5) < 0.0001
        assert result["classification"]["vegetation_coverage_percent"] == 100
        assert "output_path" not in result["classification"]
        assert str(storage_dir) not in json.dumps(result)

        saved = json.loads(
            (storage_dir / job_id / "analysis.json").read_text(
                encoding="utf-8"
            )
        )
        assert saved["status"] == "completed"
        assert saved["statistics"]["valid_pixels"] == 4


def test_process_analysis_marks_invalid_band_selection_failed() -> None:
    with tempfile.TemporaryDirectory() as temporary_directory:
        storage_dir = Path(temporary_directory)
        job_id = create_job(storage_dir, red_band=1, nir_band=1)
        with patch("app.services.analysis_job.save_analysis_record"):
            try:
                process_analysis(storage_dir, job_id)
            except ValueError as error:
                assert "different" in str(error)
            else:
                raise AssertionError("Invalid band selection should fail")

        saved = json.loads(
            (storage_dir / job_id / "analysis.json").read_text(
                encoding="utf-8"
            )
        )
        assert saved["status"] == "failed"
        assert "different" in saved["error"]


def test_result_dashboard_and_map_endpoints() -> None:
    with tempfile.TemporaryDirectory() as temporary_directory:
        storage_dir = Path(temporary_directory)
        job_id = create_job(storage_dir)
        with patch("app.services.analysis_job.save_analysis_record"):
            process_analysis(storage_dir, job_id)

        job_dir = storage_dir / job_id
        boundary = {
            "type": "Feature",
            "properties": {"private_note": "not for the map response"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [75.0, 13.0],
                    [75.1, 13.0],
                    [75.1, 13.1],
                    [75.0, 13.1],
                    [75.0, 13.0],
                ]],
            },
        }
        (job_dir / "boundary.geojson").write_text(
            json.dumps(boundary),
            encoding="utf-8",
        )

        original_storage_dir = analysis_routes.STORAGE_DIR
        analysis_routes.STORAGE_DIR = storage_dir

        def list_test_records(user_id: str) -> list[dict]:
            assert user_id == TEST_AUTH.user_id
            saved = json.loads(
                (job_dir / "analysis.json").read_text(encoding="utf-8")
            )
            return [{
                "job_id": job_id,
                "owner_id": TEST_AUTH.user_id,
                "status": saved["status"],
                "acquisition_date": saved.get("acquisition_date"),
                "processed_at": saved.get("processed_at"),
                "source_filename": saved.get("source_filename", "sample.tif"),
                "metadata": saved.get("metadata") or {},
                "statistics": saved.get("statistics"),
                "classification": saved.get("classification"),
            }]

        try:
            with (
                patch("app.routes.analysis.save_analysis_record"),
                patch(
                    "app.routes.analysis.list_analysis_records",
                    side_effect=list_test_records,
                ),
                patch(
                    "app.routes.analysis.get_analysis_owner",
                    return_value=TEST_AUTH.user_id,
                ),
            ):
                detail = analysis_routes.get_analysis(job_id, auth=TEST_AUTH)
                map_boundary = analysis_routes.get_analysis_boundary(
                    job_id,
                    auth=TEST_AUTH,
                )
                longitude, latitude = transform(
                    "EPSG:32643",
                    "EPSG:4326",
                    [500005],
                    [1499995],
                )
                pixel = analysis_routes.get_pixel_value(
                    job_id,
                    latitude[0],
                    longitude[0],
                    auth=TEST_AUTH,
                )
                summary = dashboard_routes.get_dashboard_summary(auth=TEST_AUTH)
                recent = dashboard_routes.get_dashboard_recent(auth=TEST_AUTH)
        finally:
            analysis_routes.STORAGE_DIR = original_storage_dir

        assert detail["statistics"]["valid_pixels"] == 4
        assert str(storage_dir) not in json.dumps(detail)
        assert map_boundary["features"][0]["properties"] == {}
        assert "private_note" not in json.dumps(map_boundary)
        assert pixel["ndvi"] == 0.5
        assert summary["total_analyses"] == 1
        assert summary["average_ndvi"] == 0.5
        assert summary["average_vegetation_coverage"] == 100
        assert len(recent["analyses"]) == 1
        assert "statistics" not in recent["analyses"][0]


if __name__ == "__main__":
    test_process_analysis_saves_results_without_local_paths()
    test_process_analysis_marks_invalid_band_selection_failed()
    test_result_dashboard_and_map_endpoints()
    print("SUCCESS: analysis job tests passed")
