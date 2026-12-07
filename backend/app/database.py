import os
import threading
from datetime import date, datetime

from sqlalchemy import Date, DateTime, JSON, String, create_engine, delete, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
try:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True) if DATABASE_URL else None
except Exception:
    raise RuntimeError("DATABASE_URL is invalid") from None
SessionFactory = sessionmaker(bind=engine) if engine else None
_database_initialized = False
_initialization_lock = threading.Lock()


class Base(DeclarativeBase):
    pass


class AnalysisRecord(Base):
    __tablename__ = "analyses"

    job_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    acquisition_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    raster_metadata: Mapped[dict] = mapped_column(JSON, nullable=False)
    statistics: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    classification: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class ComparisonRecord(Base):
    __tablename__ = "comparisons"

    comparison_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    earlier_job_id: Mapped[str] = mapped_column(String(36), nullable=False)
    later_job_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    results: Mapped[dict] = mapped_column(JSON, nullable=False)


class DatabaseUnavailable(RuntimeError):
    pass


def is_database_enabled() -> bool:
    return engine is not None


def initialize_database() -> None:
    global _database_initialized
    if engine is None or _database_initialized:
        return
    with _initialization_lock:
        if _database_initialized:
            return
        try:
            Base.metadata.create_all(engine)
            _database_initialized = True
        except SQLAlchemyError:
            raise DatabaseUnavailable(
                "PostgreSQL initialization failed; verify DATABASE_URL"
            ) from None


def _record_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _record_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def save_analysis_record(record: dict) -> None:
    if SessionFactory is None:
        return
    initialize_database()
    try:
        with SessionFactory.begin() as session:
            row = session.get(AnalysisRecord, record["job_id"])
            if row is None:
                row = AnalysisRecord(
                    job_id=record["job_id"],
                    status=record.get("status", "completed"),
                    source_filename=record.get("source_filename", "Uploaded raster"),
                    raster_metadata=record.get("metadata") or {},
                )
                session.add(row)
            row.status = record.get("status", "completed")
            row.acquisition_date = _record_date(record.get("acquisition_date"))
            row.processed_at = _record_datetime(record.get("processed_at"))
            row.source_filename = record.get(
                "source_filename",
                "Uploaded raster",
            )
            row.raster_metadata = record.get("metadata") or {}
            row.statistics = record.get("statistics")
            row.classification = record.get("classification")
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Analysis metadata could not be saved to PostgreSQL"
        ) from None


def list_analysis_records() -> list[dict]:
    if SessionFactory is None:
        return []
    initialize_database()
    try:
        with SessionFactory() as session:
            rows = session.scalars(
                select(AnalysisRecord).order_by(
                    AnalysisRecord.processed_at.desc().nullslast()
                )
            ).all()
            return [
                {
                    "job_id": row.job_id,
                    "status": row.status,
                    "acquisition_date": (
                        row.acquisition_date.isoformat()
                        if row.acquisition_date
                        else None
                    ),
                    "processed_at": (
                        row.processed_at.isoformat()
                        if row.processed_at
                        else None
                    ),
                    "source_filename": row.source_filename,
                    "metadata": row.raster_metadata,
                    "statistics": row.statistics,
                    "classification": row.classification,
                }
                for row in rows
            ]
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Analysis records could not be read from PostgreSQL"
        ) from None


def delete_analysis_record(job_id: str) -> None:
    if SessionFactory is None:
        return
    initialize_database()
    try:
        with SessionFactory.begin() as session:
            row = session.get(AnalysisRecord, job_id)
            if row is not None:
                session.delete(row)
            session.execute(
                delete(ComparisonRecord).where(
                    or_(
                        ComparisonRecord.earlier_job_id == job_id,
                        ComparisonRecord.later_job_id == job_id,
                    )
                )
            )
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Analysis metadata could not be deleted from PostgreSQL"
        ) from None


def save_comparison_record(record: dict) -> None:
    if SessionFactory is None:
        return
    initialize_database()
    try:
        with SessionFactory.begin() as session:
            session.add(ComparisonRecord(
                comparison_id=record["comparison_id"],
                earlier_job_id=record["earlier_job_id"],
                later_job_id=record["later_job_id"],
                created_at=_record_datetime(record["created_at"]),
                results=record["results"],
            ))
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Comparison metadata could not be saved to PostgreSQL"
        ) from None
