from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from starlette.middleware.base import BaseHTTPMiddleware

from app.auth import router as auth_router

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
from starlette.responses import JSONResponse

from app.routes.analysis import router as analysis_router
from app.routes.dashboard import router as dashboard_router
from app.database import DatabaseUnavailable, initialize_database

MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(512 * 1024 * 1024)))
MAX_REQUEST_BYTES = int(
    os.environ.get(
        "MAX_REQUEST_BYTES",
        str(2 * MAX_UPLOAD_BYTES + 1024 * 1024),
    )
)


class RequestBodyTooLarge(Exception):
    pass


def _configured_origins() -> list[str]:
    configured = os.environ.get(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174,"
        "http://localhost:5175,http://127.0.0.1:5175",
    )
    return [origin.strip() for origin in configured.split(",") if origin.strip()]


class PrivacyHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response


class AnalysisRequestSizeLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope.get("path") != "/api/analysis/analyze"
            or scope.get("method") != "POST"
        ):
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > MAX_REQUEST_BYTES:
                    await JSONResponse(
                        status_code=413,
                        content={"detail": "Upload exceeds the configured request size limit"},
                    )(scope, receive, send)
                    return
            except ValueError:
                await JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid request content length"},
                )(scope, receive, send)
                return

        received_bytes = 0

        async def limited_receive():
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > MAX_REQUEST_BYTES:
                    raise RequestBodyTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except RequestBodyTooLarge:
            await JSONResponse(
                status_code=413,
                content={"detail": "Upload exceeds the configured request size limit"},
            )(scope, receive, send)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        initialize_database()
    except DatabaseUnavailable:
        raise RuntimeError(
            "Database initialization failed; verify DATABASE_URL"
        ) from None
    yield


app = FastAPI(
    title="NDVIxplorer API",
    description="Urban Green Cover Intelligence Platform",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(AnalysisRequestSizeLimitMiddleware)
app.add_middleware(PrivacyHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)

app.include_router(auth_router)
app.include_router(analysis_router)
app.include_router(dashboard_router)


@app.get("/")
def root():
    return {
        "application": "NDVIxplorer",
        "version": "2.0.0",
        "status": "running",
    }


@app.get("/api/health")
def health():
    return {"status": "healthy"}