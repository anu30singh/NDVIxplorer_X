# NDVIxplorer

Urban Green Intelligence Platform for processing satellite imagery, measuring
vegetation coverage, comparing acquisitions, and exporting analysis reports.

## Features

- Upload GeoTIFF imagery, select Red/NIR bands, and optionally clip to a
  GeoJSON study boundary.
- Generate NDVI and vegetation classifications, area statistics, map previews,
  and processed GeoTIFF downloads.
- Inspect NDVI values on the map and control layer opacity.
- Compare dated analyses and review dashboard and vegetation summaries.
- Export a CSV report for an analysis.
- Persist analysis metadata in PostgreSQL and process uploads through Redis/RQ.

## Run with PostgreSQL and Redis

1. Copy `.env.example` to `.env`.
2. Set unique `POSTGRES_*` values. Set `DATABASE_URL` and `REDIS_URL` to use
   the internal Compose service names (`postgres` and `redis`); URL-encode
   database credentials when necessary. Keep `.env` private.
3. Start the API, worker, PostgreSQL, and Redis:

   ```powershell
   docker compose up --build
   ```

4. In a separate terminal, configure the local frontend API URL in
   `frontend/.env.local`:

   ```text
   VITE_API_BASE_URL=http://localhost:8000
   ```

5. Start the frontend:

   ```powershell
   Set-Location frontend
   npm install
   npm run dev
   ```

The API is bound to `127.0.0.1:8000`. PostgreSQL and Redis are private to the
Compose network and are not published to the host. Redis has append-only
persistence enabled. Persistent analysis files and database data use named
Docker volumes. Set `CORS_ALLOWED_ORIGINS` to the
exact browser origin(s) used by the frontend.

## Local API without Docker

From `backend`, install `requirements.txt` and start the API with
`uvicorn app.main:app --reload`.
Without `DATABASE_URL` and `REDIS_URL`, the API uses local file-based records
and processes jobs synchronously for development. Configure both environment
variables in the project-root `.env` file and run `python -m app.worker` from
`backend` to use PostgreSQL and Redis outside Compose. The API and worker load
that file locally; shell-provided values take precedence.

Important environment settings are documented in `.env.example`:

- `DATABASE_URL`, `REDIS_URL`: private service connections.
- `NDVI_STORAGE_DIR`: private persistent raster storage location.
- `MAX_UPLOAD_BYTES`, `MAX_RASTER_PIXELS`, `MAX_REQUEST_BYTES`: upload and
  processing limits.
- `CORS_ALLOWED_ORIGINS`: comma-separated allowed browser origins.
- `ANALYSIS_JOB_TIMEOUT_SECONDS`: worker job timeout.

## API overview

- `GET /api/dashboard/summary`, `GET /api/dashboard/recent`
- `POST /api/analysis/analyze`
- `GET /api/analysis/history`, `GET /api/analysis/{job_id}`
- `GET /api/analysis/{job_id}/preview`
- `GET /api/analysis/{job_id}/classification-preview`
- `GET /api/analysis/{job_id}/boundary`, `GET /api/analysis/{job_id}/pixel`
- `GET /api/analysis/{job_id}/download?asset=ndvi|classification`
- `GET /api/analysis/{job_id}/report`
- `DELETE /api/analysis/{job_id}`
- `POST /api/analysis/compare`

Analysis records expose summary metadata only. Original uploads and server
filesystem paths are not returned by the API. Downloads are limited to
processed outputs explicitly requested by the user.

## Deployment and privacy

This project does not currently implement user accounts or tenant isolation.
Keep the API private to a trusted single-user environment; before exposing it
to the public internet or multiple users, place it behind an authenticated
gateway and add per-user authorization and storage isolation. Do not put
database, Redis, or other credentials in frontend `VITE_*` variables.
