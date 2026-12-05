from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.analysis import router as analysis_router

app = FastAPI(
    title="NDVIxplorer API",
    description="Urban Green Cover Intelligence Platform",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analysis_router)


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