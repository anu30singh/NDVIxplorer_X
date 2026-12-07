# NDVIxplorer

**Urban Green Intelligence Platform** — a geospatial application for analyzing vegetation from satellite imagery, comparing acquisitions over time, and summarizing green-cover results.

## Project at a glance

- **Frontend:** React, TypeScript, Vite, Leaflet, Recharts
- **API:** Python, FastAPI
- **Geospatial processing:** Rasterio and NumPy
- **Persistence:** PostgreSQL for analysis and comparison metadata; private filesystem storage for raster files
- **Background jobs:** Redis and RQ
- **Local development:** Docker Compose, with a synchronous file-based fallback when PostgreSQL and Redis are not configured

## Features

- Upload a GeoTIFF, choose red and near-infrared (NIR) bands, and optionally provide an acquisition date and GeoJSON boundary.
- Validate the raster and selected bands, optionally clip to the boundary, and produce NDVI and vegetation-classification GeoTIFFs.
- View NDVI and classification previews, toggle map layers, adjust opacity, and inspect pixel values.
- Review NDVI statistics, class-wise area, vegetation coverage, and dense-vegetation area.
- Compare two dated analyses, view vegetation gain/loss/stable summaries, and preview the change raster.
- Use dashboard summaries and recent-analysis history; download processed rasters and CSV reports.
- Configure storage, request limits, CORS origins, database, and queue connections through environment variables.

## Processing approach

### NDVI

For each valid pixel, the API calculates:

```text
NDVI = (NIR - Red) / (NIR + Red)
```

Masked, non-finite, and zero-denominator pixels are excluded. Raster processing is performed in windows so the full image does not need to be loaded into memory at once.

### Vegetation classification and area

The default NDVI thresholds are `0.0`, `0.2`, `0.4`, and `0.6`, producing five classes: below zero, bare/very sparse, sparse, moderate, and dense vegetation. Coverage counts the sparse, moderate, and dense classes.

Area is calculated from the raster's affine transform and pixel counts. Area calculations currently require a projected coordinate reference system with metre units; geographic coordinates in degrees are not suitable for these calculations.

### Temporal comparison

The later NDVI raster is reprojected and aligned to the earlier raster's grid before subtracting earlier values from later values. By default, changes above `0.05` are marked as gain, below `-0.05` as loss, and values between them as stable. A comparison requires two analyses with acquisition dates and overlapping valid pixels.

## Architecture

```text
React browser app
       |
       v
FastAPI API ------> PostgreSQL (analysis/comparison metadata)
       |                         ^
       v                         |
Redis queue ------> RQ worker ---+
                         |
                         v
               Shared persistent raster storage
```

In the Compose setup, the API and worker connect to PostgreSQL and Redis using the private service names `postgres` and `redis`. The worker and API share the analysis-storage volume. PostgreSQL stores metadata and summaries; raster files remain in persistent file storage.

For simple local development, leave `DATABASE_URL` and `REDIS_URL` unset. The API then uses file-based records and processes jobs synchronously. **pgAdmin is optional**: it is a database client, not part of the analysis workflow. PostgreSQL is not published to the host by default; a desktop pgAdmin needs an explicit loopback-only port mapping to connect from Windows.

## Run locally with Docker Compose

From the project root (the directory containing `docker-compose.yml`):

1. Copy the example environment file and edit `.env`:

   ```powershell
   Copy-Item .env.example .env
   ```

   Set `POSTGRES_DB`, `POSTGRES_USER`, and a strong unique `POSTGRES_PASSWORD`. Make the credentials in `DATABASE_URL` match; URL-encode special characters in the URL password. Keep `.env` private and never put database or Redis credentials in frontend `VITE_*` variables.

2. Start the API, worker, PostgreSQL, and Redis:

   ```powershell
   docker compose up --build
   ```

   The API is available at `http://localhost:8000`. PostgreSQL and Redis remain private to the Compose network. Compose configures raster storage on a persistent named volume.

3. In a second terminal, set the frontend API URL in `frontend/.env.local`:

   ```text
   VITE_API_BASE_URL=http://localhost:8000
   ```

4. Start the frontend:

   ```powershell
   Set-Location frontend
   npm ci
   npm run dev
   ```

   Open `http://localhost:5173`.

The default allowed browser origin is `http://localhost:5173`. If the frontend uses a different origin, set `CORS_ALLOWED_ORIGINS` to that exact origin in `.env`.

## Run the API without Docker

From the project root, create a Python environment and install backend dependencies:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Without `DATABASE_URL` and `REDIS_URL`, this uses the local synchronous, file-based development mode. To use PostgreSQL and Redis outside Compose, configure their connection URLs in the project-root `.env` and run the worker from `backend` in a separate terminal:

```powershell
python -m app.worker
```

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/dashboard/summary` | Dashboard metrics |
| `GET` | `/api/dashboard/recent` | Recent analyses |
| `POST` | `/api/analysis/analyze` | Upload and analyze a GeoTIFF |
| `GET` | `/api/analysis/history` | List analyses |
| `GET` | `/api/analysis/{job_id}` | Get analysis status and results |
| `GET` | `/api/analysis/{job_id}/preview` | NDVI map preview |
| `GET` | `/api/analysis/{job_id}/classification-preview` | Classification preview |
| `GET` | `/api/analysis/{job_id}/download?asset=ndvi` | Download the processed NDVI raster |
| `GET` | `/api/analysis/{job_id}/report` | Download an analysis CSV report |
| `DELETE` | `/api/analysis/{job_id}` | Delete an analysis |
| `POST` | `/api/analysis/compare` | Compare two dated analyses |
| `GET` | `/api/analysis/comparisons/{comparison_id}/preview` | Preview a comparison |

Interactive API documentation is available at `http://localhost:8000/docs` while the API is running.

## Tests

With backend dependencies installed, run these from the `backend` directory:

```powershell
python scripts/test_analysis_job.py
python scripts/test_temporal.py
python -m compileall app
```

The focused scripts create temporary synthetic rasters and cover the analysis workflow, statistics, comparison, and selected API behaviors. The Compose file can be checked with:

```powershell
docker compose config --quiet
```

## Demo and resume links

- **Source code:** Add the public repository URL here when ready.
- **Live demo:** Not currently deployed.
- **Demo video:** Add a short recording link here when available.

## Limitations and security

- This project does not currently implement user accounts, authentication, or tenant isolation. Keep it private or restricted to a trusted single-user environment; do not expose it as a public upload service until access control and per-user data isolation are implemented.
- Keep PostgreSQL and Redis private. Do not commit `.env` or put secrets in frontend variables.
- Area calculations require projected metre-based CRS inputs.
- OpenStreetMap tiles are an optional external basemap; enabling them sends tile requests to the tile provider.
- For a public deployment, configure authentication, storage retention, rate limits, monitoring, and persistent storage appropriate to the deployment platform.
