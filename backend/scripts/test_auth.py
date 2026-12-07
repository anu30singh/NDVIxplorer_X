import json
import os
import sqlite3
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DIRECTORY = tempfile.TemporaryDirectory()
DATABASE_PATH = Path(TEST_DIRECTORY.name) / "auth-test.sqlite3"
connection = sqlite3.connect(DATABASE_PATH)
try:
    connection.executescript(
        """
        CREATE TABLE analyses (
            job_id VARCHAR(36) PRIMARY KEY,
            status VARCHAR(20) NOT NULL,
            acquisition_date DATE,
            processed_at DATETIME,
            source_filename VARCHAR(255) NOT NULL,
            raster_metadata JSON NOT NULL,
            statistics JSON,
            classification JSON
        );
        CREATE TABLE comparisons (
            comparison_id VARCHAR(36) PRIMARY KEY,
            earlier_job_id VARCHAR(36) NOT NULL,
            later_job_id VARCHAR(36) NOT NULL,
            created_at DATETIME NOT NULL,
            results JSON NOT NULL
        );
        """
    )
finally:
    connection.close()
os.environ["DATABASE_URL"] = (
    f"sqlite:///{DATABASE_PATH.as_posix()}"
)
os.environ["NDVI_STORAGE_DIR"] = str(Path(TEST_DIRECTORY.name) / "analysis-storage")
os.environ["APP_ENV"] = "development"
os.environ["AUTH_COOKIE_SECURE"] = "false"
os.environ.pop("CORS_ALLOWED_ORIGINS", None)
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from app.database import (
    engine,
    find_user_by_email,
    get_analysis_owner,
    initialize_database,
    save_analysis_record,
    save_comparison_record,
)
from app.main import app


PASSWORD = "correct-horse-battery-staple"
DEV_ORIGIN = "http://127.0.0.1:5175"


class AuthenticationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        initialize_database()
        cls.storage_dir = Path(os.environ["NDVI_STORAGE_DIR"])
        cls.storage_dir.mkdir(parents=True, exist_ok=True)
        legacy_id = str(uuid.uuid4())
        connection = sqlite3.connect(DATABASE_PATH)
        try:
            connection.execute(
                """
                INSERT INTO analyses (
                    job_id, status, source_filename, raster_metadata
                ) VALUES (?, 'completed', 'legacy.tif', '{}')
                """,
                (legacy_id,),
            )
            connection.commit()
        finally:
            connection.close()
        legacy_dir = cls.storage_dir / legacy_id
        legacy_dir.mkdir()
        (legacy_dir / "analysis.json").write_text(
            json.dumps({
                "job_id": legacy_id,
                "status": "completed",
                "source_filename": "legacy.tif",
            }),
            encoding="utf-8",
        )
        (legacy_dir / "ndvi.tif").write_bytes(b"fixture")
        cls.legacy_id = legacy_id
        if get_analysis_owner(legacy_id) is not None:
            raise AssertionError("Legacy analysis should remain unassigned")

    @classmethod
    def tearDownClass(cls) -> None:
        engine.dispose()
        TEST_DIRECTORY.cleanup()

    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.headers.update({"Origin": DEV_ORIGIN})
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)

    def register(self) -> tuple[str, str]:
        email = f"{uuid.uuid4().hex}@example.com"
        response = self.client.post(
            "/api/auth/register",
            json={"email": email, "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 201)
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        self.assertIn("samesite=lax", response.headers["set-cookie"].lower())
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            DEV_ORIGIN,
        )
        self.assertEqual(
            response.headers["access-control-allow-credentials"],
            "true",
        )
        data = response.json()
        return data["user"]["id"], data["csrf_token"]

    def test_vite_fallback_origin_is_allowed(self) -> None:
        origin = DEV_ORIGIN
        preflight = self.client.options(
            "/api/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(preflight.status_code, 200)
        self.assertEqual(
            preflight.headers["access-control-allow-origin"],
            origin,
        )

        registration = self.client.post(
            "/api/auth/register",
            headers={"Origin": origin},
            json={
                "email": f"{uuid.uuid4().hex}@example.com",
                "password": PASSWORD,
            },
        )
        self.assertEqual(registration.status_code, 201)

    def test_registration_login_session_and_csrf_logout(self) -> None:
        user_id, csrf_token = self.register()
        email = self.client.get("/api/auth/me").json()["user"]["email"]

        stored_user = find_user_by_email(email)
        self.assertIsNotNone(stored_user)
        self.assertNotEqual(stored_user["password_hash"], PASSWORD)
        self.assertTrue(stored_user["password_hash"].startswith("$argon2id$"))

        self.assertEqual(
            self.client.post("/api/auth/logout").status_code,
            403,
        )
        logout = self.client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(logout.status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

        login = self.client.post(
            "/api/auth/login",
            json={"email": email.upper(), "password": PASSWORD},
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()["user"]["id"], user_id)
        self.assertNotEqual(login.json()["csrf_token"], csrf_token)
        self.assertEqual(
            self.client.post(
                "/api/auth/login",
                json={"email": email, "password": "wrong-password-long"},
            ).status_code,
            401,
        )

    def test_analysis_ownership_is_enforced_for_users(self) -> None:
        owner_id, _owner_csrf = self.register()
        other_client = TestClient(app)
        other_client.headers.update({"Origin": DEV_ORIGIN})
        other_client.__enter__()
        try:
            response = other_client.post(
                "/api/auth/register",
                json={
                    "email": f"{uuid.uuid4().hex}@example.com",
                    "password": PASSWORD,
                },
            )
            self.assertEqual(response.status_code, 201)
            other_user_id = response.json()["user"]["id"]
            csrf_token = response.json()["csrf_token"]
            owner_job = self._create_analysis(owner_id, "owner.tif")
            later_owner_job = self._create_analysis(owner_id, "owner-later.tif")
            other_job = self._create_analysis(other_user_id, "other.tif")
            comparison_id = str(uuid.uuid4())
            save_comparison_record({
                "comparison_id": comparison_id,
                "earlier_job_id": owner_job,
                "later_job_id": later_owner_job,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "results": {},
                "owner_id": owner_id,
            })

            private_analysis_paths = [
                f"/api/analysis/{owner_job}",
                f"/api/analysis/{owner_job}/download?asset=ndvi",
                f"/api/analysis/{owner_job}/report",
                f"/api/analysis/{owner_job}/boundary",
                f"/api/analysis/{owner_job}/pixel?latitude=0&longitude=0",
                f"/api/analysis/{owner_job}/preview",
                f"/api/analysis/{owner_job}/classification-preview",
            ]
            for path in private_analysis_paths:
                with self.subTest(path=path):
                    self.assertEqual(other_client.get(path).status_code, 404)
            self.assertEqual(
                other_client.get(
                    f"/api/analysis/comparisons/{comparison_id}/preview"
                ).status_code,
                404,
            )
            self.assertEqual(
                other_client.get("/api/analysis/history").json()["total"],
                1,
            )
            self.assertEqual(
                other_client.get("/api/analysis/history").json()["analyses"][0][
                    "source_filename"
                ],
                "other.tif",
            )
            self.assertEqual(
                other_client.get("/api/dashboard/summary").json()["total_analyses"],
                1,
            )
            compare_response = other_client.post(
                "/api/analysis/compare",
                data={
                    "earlier_job_id": owner_job,
                    "later_job_id": other_job,
                },
                headers={"X-CSRF-Token": csrf_token},
            )
            self.assertEqual(compare_response.status_code, 404)

            delete_response = other_client.delete(
                f"/api/analysis/{owner_job}",
                headers={"X-CSRF-Token": csrf_token},
            )
            self.assertEqual(delete_response.status_code, 404)
            self.assertTrue((self.storage_dir / owner_job).is_dir())
        finally:
            other_client.__exit__(None, None, None)

        owner_history = self.client.get("/api/analysis/history").json()
        self.assertEqual(owner_history["total"], 2)
        self.assertEqual(
            {item["source_filename"] for item in owner_history["analyses"]},
            {"owner.tif", "owner-later.tif"},
        )

    def test_analysis_routes_require_authentication(self) -> None:
        anonymous = TestClient(app)
        try:
            self.assertEqual(
                anonymous.get("/api/analysis/history").status_code,
                401,
            )
            self.assertEqual(
                anonymous.get("/api/dashboard/summary").status_code,
                401,
            )
        finally:
            anonymous.close()

    def _create_analysis(self, owner_id: str, filename: str) -> str:
        job_id = str(uuid.uuid4())
        job_dir = self.storage_dir / job_id
        job_dir.mkdir()
        record = {
            "job_id": job_id,
            "owner_id": owner_id,
            "status": "completed",
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "acquisition_date": None,
            "source_filename": filename,
            "metadata": {},
            "statistics": {
                "mean": 0.4,
                "spatial": {"vegetation_coverage_percent": 60},
            },
            "classification": {},
        }
        (job_dir / "analysis.json").write_text(
            json.dumps(record),
            encoding="utf-8",
        )
        (job_dir / "ndvi.tif").write_bytes(b"fixture")
        save_analysis_record(record)
        return job_id


if __name__ == "__main__":
    unittest.main()
