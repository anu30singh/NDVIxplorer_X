from fastapi import APIRouter, Depends

from app.auth import AuthContext, get_current_auth
from app.routes.analysis import _history_records


router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    auth: AuthContext = Depends(get_current_auth),
):
    analyses = _history_records(auth.user_id)
    ndvi_values = [
        item["statistics"]["mean"]
        for item in analyses
        if isinstance(item.get("statistics"), dict)
        and isinstance(item["statistics"].get("mean"), (int, float))
    ]
    coverage_values = [
        item["statistics"]["spatial"]["vegetation_coverage_percent"]
        for item in analyses
        if isinstance(item.get("statistics"), dict)
        and isinstance(item["statistics"].get("spatial"), dict)
        and isinstance(
            item["statistics"]["spatial"].get("vegetation_coverage_percent"),
            (int, float),
        )
    ]

    return {
        "total_analyses": len(analyses),
        "average_ndvi": (
            sum(ndvi_values) / len(ndvi_values) if ndvi_values else None
        ),
        "average_vegetation_coverage": (
            sum(coverage_values) / len(coverage_values)
            if coverage_values
            else None
        ),
        "comparison_ready": sum(
            1 for item in analyses if item["compare_ready"]
        ),
    }


@router.get("/recent")
def get_dashboard_recent(
    auth: AuthContext = Depends(get_current_auth),
):
    analyses = _history_records(auth.user_id)[:5]
    return {
        "analyses": [
            {
                "job_id": item["job_id"],
                "acquisition_date": item["acquisition_date"],
                "processed_at": item["processed_at"],
                "source_filename": item["source_filename"],
                "compare_ready": item["compare_ready"],
            }
            for item in analyses
        ]
    }
