# NDVIxplorer

**Urban Green Intelligence Platform** — a geospatial application for analyzing vegetation from satellite imagery, comparing acquisitions over time, and summarizing green-cover results.

## Project at a glance

- **Frontend:** React, TypeScript, Vite, Leaflet, Recharts
- **API:** Python, FastAPI
- **Geospatial processing:** Rasterio and NumPy
- **Authentication:** Email and password with Argon2id password hashing and server-side sessions
- **Persistence:** PostgreSQL in Docker Compose; SQLite for local API development; private filesystem storage for raster files
- **Background jobs:** Redis and RQ
- **Local development:** Docker Compose or a synchronous SQLite + file-storage fallback when PostgreSQL and Redis are unset

## Features

- Upload a GeoTIFF, choose red and near-infrared (NIR) bands, and optionally provide an acquisition date and GeoJSON boundary.
- Validate the raster and selected bands, optionally clip to the boundary, and produce NDVI and vegetation-classification GeoTIFFs.
- View NDVI and classification previews, toggle map layers, adjust opacity, and inspect pixel values.
- Review NDVI statistics, class-wise area, vegetation coverage, and dense-vegetation area.
- Compare two dated analyses, view vegetation gain/loss/stable summaries, and preview the change raster.
- Use dashboard summaries and recent-analysis history; download processed rasters and CSV reports.
- Create an account and keep analysis history isolated between users.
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
FastAPI API ------> PostgreSQL / SQLite (accounts, sessions, analysis metadata)
       |                         ^
       v                         |
Redis queue ------> RQ worker ---+
                         |
                         v
               Shared persistent raster storage
```

In the Compose setup, the API and worker connect to PostgreSQL and Redis using the private service names `postgres` and `redis`. The worker and API share the analysis-storage volume. PostgreSQL stores metadata and summaries; raster files remain in persistent file storage.

For local development without Docker, the API uses a local SQLite database for accounts and metadata, and processes jobs synchronously when `REDIS_URL` is unset. **pgAdmin is optional**: it is a database client, not part of the analysis workflow. In the Compose setup, PostgreSQL is available to desktop tools on `127.0.0.1:5433`; Compose starts the database and the API creates its tables automatically.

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

   The API is available at `http://localhost:8001`. PostgreSQL and Redis remain private to the Compose network. Compose configures raster storage on a persistent named volume.

3. In a second terminal, set the frontend API URL in `frontend/.env.local`:

   ```text
   VITE_API_BASE_URL=http://localhost:8001
   ```

4. Start the frontend:

   ```powershell
   Set-Location frontend
   npm ci
   npm run dev
   ```

   Open `http://localhost:5173` (Vite may select ports 5174 or 5175 if needed).

Use the same host (`localhost`) for the frontend and API so the session cookie remains same-site. The development defaults allow Vite on ports 5173–5175. If you use another origin, add that exact origin to `CORS_ALLOWED_ORIGINS` in `.env` and restart the API. Keep `APP_ENV=development` and `AUTH_COOKIE_SECURE=false` for local HTTP development. In deployment, set `APP_ENV=production`, configure PostgreSQL, and set `AUTH_COOKIE_SECURE=true` behind HTTPS.

## Run the API without Docker

From the project root, create a Python environment and install backend dependencies:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Without `DATABASE_URL` and `REDIS_URL`, this uses the local SQLite database and synchronous development mode. To use PostgreSQL and Redis outside Compose, configure their connection URLs in the project-root `.env` and run the worker from `backend` in a separate terminal:

```powershell
python -m app.worker
```

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/auth/register` | Create an email/password account |
| `POST` | `/api/auth/login` | Sign in and create a session |
| `GET` | `/api/auth/me` | Get the current session |
| `POST` | `/api/auth/logout` | End the current session |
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
Authenticated `POST` and `DELETE` requests require the `X-CSRF-Token` returned by `/api/auth/login`, `/api/auth/register`, or `/api/auth/me`.

## Tests

Install the test dependencies and run these from the `backend` directory:

```powershell
python -m pip install -r requirements-test.txt
python scripts/test_auth.py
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

- GitHub sign-in is deferred. Email verification and password recovery are not configured; do not use a password you use elsewhere.
- Analysis, comparison, preview, report, and dashboard APIs require a session and check per-user ownership. Legacy records without an owner are not shown to signed-in users.
- This is a portfolio demo, not a production upload service. Add request rate limits, email verification/recovery, monitoring, and an explicit retention policy before inviting unrestricted public use.
- Keep PostgreSQL and Redis private. Do not commit `.env` or put secrets in frontend variables.
- Use a same-site frontend/API domain (for example, `app.example.com` and `api.example.com`) so browsers can send the secure session cookie reliably.
- Area calculations require projected metre-based CRS inputs.
- OpenStreetMap tiles are an optional external basemap; enabling them sends tile requests to the tile provider.
- For deployment, use HTTPS, set `AUTH_COOKIE_SECURE=true`, allow only the production frontend origin, and use persistent private storage.
