# NDVIxplorer

**A focused workspace for turning satellite vegetation imagery into understandable maps, metrics, and change summaries.**

NDVIxplorer is a geospatial application for analyzing user-provided multispectral GeoTIFFs. Upload an image, select its red and near-infrared (NIR) bands, and explore NDVI, vegetation coverage, and change between dated acquisitions—all in one browser-based workflow.

> **Project status:** Active development / portfolio project. There is no hosted demo yet. Use representative data for evaluation; this project is not a production environmental-monitoring service.

## What you can do

- **Analyze GeoTIFF imagery:** choose red and NIR bands and optionally add an acquisition date.
- **Focus on a study area:** upload a GeoJSON polygon to restrict processing to a boundary.
- **Explore vegetation results:** view an NDVI preview, vegetation-classification map, pixel values, summary statistics, and area estimates.
- **Compare acquisitions:** align two dated NDVI outputs and summarize vegetation gain, loss, and stable areas.
- **Keep work organized:** browse your analysis history and dashboard, reopen results, and delete analyses.
- **Export results:** download NDVI or classification GeoTIFFs and a CSV report.
- **Work with your own data:** imagery is supplied by the user; NDVIxplorer does not currently provide a satellite imagery catalog or imagery-download service.

## User flow

```mermaid
flowchart LR
    A[Create an account or sign in] --> B[Upload a multispectral GeoTIFF]
    B --> C[Choose red and NIR bands]
    C --> D{Add study area?}
    D -- Optional GeoJSON polygon --> E[Set acquisition date]
    D -- No boundary --> E
    E --> F[Generate NDVI and vegetation classification]
    F --> G[Explore maps, pixel values, and metrics]
    G --> H[Save to account history]
    H --> I{Have two dated analyses?}
    I -- Yes --> J[Compare change over time]
    I -- Not yet --> K[Download GeoTIFFs or CSV report]
    J --> K
```

### A typical session

1. **Sign in or create an account.** Each account has its own analysis history.
2. **Start a new analysis.** Upload a `.tif` or `.tiff`, set the red and NIR band numbers, and optionally provide the image acquisition date.
3. **Optionally add a boundary.** Upload a GeoJSON polygon in WGS84 (`EPSG:4326`) to limit the study area.
4. **Review the output.** Explore NDVI and classification previews, summary statistics, vegetation coverage, class areas, and pixel values.
5. **Compare or export.** Choose two dated analyses in chronological order to inspect change, or download the processed rasters and CSV report.

Comparison requires two completed analyses with acquisition dates and overlapping valid pixels. Area estimates require a projected raster coordinate system with metre units.

## Intended audience

NDVIxplorer is designed for people who need a straightforward, repeatable way to inspect vegetation in imagery they already have:

| Audience | Example task |
| --- | --- |
| Urban planners and municipal green-space teams | Review vegetation patterns across parks, neighborhoods, or development areas. |
| Environmental and GIS consultants | Produce a quick vegetation summary for a defined client study area. |
| Researchers and students | Explore NDVI and compare observations from two acquisition dates. |
| NGOs and conservation teams | Review vegetation indicators for a project area and communicate a first-pass result. |
| Remote-sensing learners and developers | Study an end-to-end geospatial application built with familiar web and Python tools. |

These are intended use cases, not validated customer segments or claims of measured demand. Results are analytical aids and should be checked against suitable imagery, field observations, and domain expertise.

## Market context and product positioning

### The landscape

Geospatial analysis already has powerful established options. **QGIS** is a free, open-source desktop GIS with broad mapping, data integration, and analysis capabilities ([official QGIS site](https://qgis.org/)). **Google Earth Engine** combines a large satellite and geospatial data catalog with cloud-scale analysis tools for scientific and other geospatial work ([official Earth Engine site](https://earthengine.google.com/)).

Those platforms serve broad needs. NDVIxplorer takes a narrower approach: it focuses on the path from an **analyst-provided GeoTIFF** to an **NDVI result, vegetation summary, dated comparison, and downloadable report** in a single web application.

| Option | Best suited to | NDVIxplorer's intended fit |
| --- | --- | --- |
| Desktop GIS such as QGIS | Broad desktop GIS workflows, cartography, data management, and extensible analysis. | A more guided, purpose-focused workflow when the imagery is already prepared and the task is specifically vegetation analysis. |
| Cloud geospatial platforms such as Earth Engine | Working with extensive imagery catalogs and building flexible, large-scale analyses. | A compact workspace for uploading and reviewing a small set of user-selected rasters rather than discovering imagery or writing custom cloud analysis code. |
| NDVIxplorer | NDVI, vegetation classification, per-analysis metrics, simple two-date comparisons, and exports from uploaded GeoTIFFs. | Best when that focused workflow is more useful than a general GIS or a programmable planetary-scale platform. |

### Product thesis

For a small study, a user may otherwise need to move between raster-processing scripts, GIS tools, spreadsheets, and map exports. NDVIxplorer brings a defined subset of that workflow together: upload, calculate, inspect, compare, and export. The intended benefit is less workflow friction—not a claim that the application replaces a full GIS, an imagery provider, or scientific review.

This is a **qualitative product landscape**, not a formal market-sizing study. No total-addressable-market estimate, customer survey, or competitor benchmark is claimed here.

## How NDVIxplorer works

For each valid pixel, NDVIxplorer calculates:

```text
NDVI = (NIR - Red) / (NIR + Red)
```

Masked, non-finite, and zero-denominator pixels are excluded. Raster processing is performed in windows so the full image does not need to be loaded into memory at once.

The default classification thresholds are `0.0`, `0.2`, `0.4`, and `0.6`, producing five NDVI classes from below-zero values through dense vegetation. Coverage counts the sparse, moderate, and dense vegetation classes.

For temporal comparison, the later NDVI raster is reprojected and aligned to the earlier raster's grid before pixel-level differences are calculated. By default, changes above `0.05` are marked as gain, below `-0.05` as loss, and values between those thresholds as stable.

## Technology

| Area | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, Leaflet, Recharts |
| API | Python, FastAPI, Pydantic |
| Geospatial processing | Rasterio, NumPy |
| Authentication | Argon2 password hashing, server-side sessions, CSRF protection |
| Metadata | PostgreSQL with Docker Compose; SQLite for local development |
| Background processing | Redis and RQ in the Compose setup; synchronous processing when Redis is not configured |
| Storage | Filesystem, shared by API and worker in the Compose setup |

## Run locally with Docker Compose

### Prerequisites

- Docker Desktop with Docker Compose
- Node.js and npm

### 1. Configure the backend

From the project root (the directory containing `docker-compose.yml`), copy the sample environment file:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set at least:

```dotenv
APP_ENV=development
POSTGRES_DB=ndvi
POSTGRES_USER=ndvi_user
POSTGRES_PASSWORD=replace_with_a_unique_password
DATABASE_URL=postgresql://ndvi_user:replace_with_a_unique_password@postgres/ndvi
REDIS_URL=redis://redis:6379/0
API_HOST_PORT=8001
AUTH_COOKIE_SECURE=false
```

Use the same database name, user, and password in `DATABASE_URL` and the corresponding `POSTGRES_*` settings. URL-encode special characters in the URL password. Keep `.env` private; never put database or Redis credentials in frontend `VITE_*` variables.

### 2. Start the API and data services

```powershell
docker compose up --build
```

Compose starts PostgreSQL, Redis, the API, and the background worker. The API should respond at `http://localhost:8001`; confirm it is healthy at [`http://localhost:8001/api/health`](http://localhost:8001/api/health).

### 3. Start the frontend

Open a second terminal:

```powershell
Set-Location frontend
```

Create `frontend/.env.local` with:

```dotenv
VITE_API_BASE_URL=http://localhost:8001
```

Then install dependencies and start Vite:

```powershell
npm ci
npm run dev
```

Open the local URL printed by Vite, usually `http://localhost:5173`. If Vite selects another port, add that exact origin to `CORS_ALLOWED_ORIGINS` in the project-root `.env` and restart the API. Use `localhost` consistently for both frontend and API during local development so session cookies remain same-site.

### Local API without Docker

The backend can use SQLite and process analyses synchronously when `DATABASE_URL` and `REDIS_URL` are unset. From the project root:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DATABASE_URL = ""
$env:REDIS_URL = ""
python -m uvicorn app.main:app --reload --port 8001
```

If a project-root `.env` is configured for Docker, explicitly clearing these two variables in the same terminal selects the local SQLite/synchronous mode. To use PostgreSQL and Redis outside Compose, configure reachable service URLs and run the worker separately:

```powershell
python -m app.worker
```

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
               Shared raster storage
```

In Compose, the API and worker connect to PostgreSQL and Redis using the private service names `postgres` and `redis`; both share the persistent analysis-storage volume. PostgreSQL stores metadata and summaries, while raster files are kept in filesystem storage. In local SQLite mode, analyses run synchronously without Redis or a worker.

## API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `POST` | `/api/auth/register` | Create an account |
| `POST` | `/api/auth/login` | Sign in and create a session |
| `GET` | `/api/auth/me` | Get the current session |
| `POST` | `/api/auth/logout` | End the current session |
| `GET` | `/api/dashboard/summary` | Dashboard metrics |
| `GET` | `/api/dashboard/recent` | Recent analyses |
| `POST` | `/api/analysis/analyze` | Upload and analyze a GeoTIFF |
| `GET` | `/api/analysis/history` | List the signed-in user's analyses |
| `GET` | `/api/analysis/{job_id}` | Get analysis status and results |
| `POST` | `/api/analysis/compare` | Compare two dated analyses |
| `GET` | `/api/analysis/{job_id}/preview` | NDVI map preview |
| `GET` | `/api/analysis/{job_id}/classification-preview` | Classification preview |
| `GET` | `/api/analysis/{job_id}/download?asset=ndvi` | Download an NDVI or classification GeoTIFF |
| `GET` | `/api/analysis/{job_id}/report` | Download a CSV report |
| `DELETE` | `/api/analysis/{job_id}` | Delete an analysis |

Interactive API documentation is available at `http://localhost:8001/docs` when using the default Compose port. Authenticated `POST` and `DELETE` requests require the `X-CSRF-Token` returned by login, registration, or the current-session endpoint.

## Development and tests

Frontend checks (run from `frontend`):

```powershell
npm run lint
npm run build
```

Backend checks (run from `backend`, with test dependencies installed):

```powershell
python -m pip install -r requirements-test.txt
python scripts/test_auth.py
python scripts/test_analysis_job.py
python scripts/test_temporal.py
python -m compileall app
```

The test scripts cover authentication, analysis processing, and temporal comparison. Compose configuration can be checked from the project root with:

```powershell
docker compose config --quiet
```

## Limitations and responsible use

- This project analyzes **user-supplied GeoTIFFs**; it does not search for or download satellite imagery.
- Accurate area calculations require a projected coordinate reference system with metre units. Geographic coordinates in degrees are not suitable for area measurement.
- Temporal comparison requires dated analyses and overlapping valid pixels. Comparisons are pixel-level summaries, not causal explanations of land-cover change.
- Results depend on input imagery, band selection, preprocessing, resolution, cloud/shadow masking, and the chosen thresholds. Validate them before using them to support operational or policy decisions.
- Email verification and password recovery are not configured. Do not reuse a personal password.
- This is a portfolio/demo application, not a production upload service. Before public deployment, add rate limiting, operational monitoring, a retention policy, and appropriate identity/recovery controls.
- For deployment, use HTTPS, set `APP_ENV=production` and `AUTH_COOKIE_SECURE=true`, allow only trusted frontend origins, and use private persistent storage. Do not expose PostgreSQL or Redis publicly.
- OpenStreetMap tiles may be used as an optional basemap; enabling them sends tile requests to the tile provider.

## Contributing

Issues and pull requests are welcome. For a useful report, include the steps to reproduce, expected and actual behavior, and relevant environment details. Never include credentials, private imagery, or other sensitive data in an issue.

## License

No `LICENSE` file is currently included. Until a license is added, do not assume the code is available for redistribution or reuse.
