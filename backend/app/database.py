import os
import threading
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    JSON,
    String,
    create_engine,
    delete,
    inspect,
    or_,
    select,
    text,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


BACKEND_DIR = Path(__file__).resolve().parents[1]
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if not DATABASE_URL:
    if APP_ENV in {"production", "prod"}:
        raise RuntimeError("DATABASE_URL must be configured in production")
    DATABASE_URL = f"sqlite:///{(BACKEND_DIR / 'local.sqlite3').as_posix()}"
try:
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        connect_args=(
            {"check_same_thread": False}
            if DATABASE_URL.startswith("sqlite:")
            else {}
        ),
    )
except Exception:
    raise RuntimeError("DATABASE_URL is invalid") from None
SessionFactory = sessionmaker(bind=engine)
_database_initialized = False
_initialization_lock = threading.Lock()


class Base(DeclarativeBase):
    pass


class UserRecord(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class AuthSessionRecord(Base):
    __tablename__ = "auth_sessions"

    session_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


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
    owner_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.user_id"),
        nullable=True,
    )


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
    owner_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.user_id"),
        nullable=True,
    )


class DatabaseUnavailable(RuntimeError):
    pass


def create_user(email: str, password_hash: str) -> dict | None:
    initialize_database()
    user = UserRecord(
        user_id=str(uuid.uuid4()),
        email=email,
        password_hash=password_hash,
        created_at=datetime.now(timezone.utc),
    )
    try:
        with SessionFactory.begin() as session:
            session.add(user)
            session.flush()
            return {
                "user_id": user.user_id,
                "email": user.email,
                "password_hash": user.password_hash,
            }
    except IntegrityError:
        return None
    except SQLAlchemyError:
        raise DatabaseUnavailable("The account could not be created") from None


def find_user_by_email(email: str) -> dict | None:
    initialize_database()
    try:
        with SessionFactory() as session:
            user = session.scalar(
                select(UserRecord).where(UserRecord.email == email)
            )
            if user is None:
                return None
            return {
                "user_id": user.user_id,
                "email": user.email,
                "password_hash": user.password_hash,
            }
    except SQLAlchemyError:
        raise DatabaseUnavailable("The account store is unavailable") from None


def create_auth_session(
    user_id: str,
    token_hash: str,
    csrf_token: str,
    expires_at: datetime,
) -> None:
    initialize_database()
    try:
        with SessionFactory.begin() as session:
            session.execute(
                delete(AuthSessionRecord).where(
                    AuthSessionRecord.expires_at <= datetime.now(timezone.utc)
                )
            )
            session.add(AuthSessionRecord(
                session_id=str(uuid.uuid4()),
                user_id=user_id,
                token_hash=token_hash,
                csrf_token=csrf_token,
                expires_at=expires_at,
            ))
    except SQLAlchemyError:
        raise DatabaseUnavailable("The session could not be created") from None


def find_auth_session(token_hash: str) -> dict | None:
    initialize_database()
    try:
        with SessionFactory() as session:
            auth_session = session.scalar(
                select(AuthSessionRecord).where(
                    AuthSessionRecord.token_hash == token_hash,
                    AuthSessionRecord.expires_at > datetime.now(timezone.utc),
                )
            )
            if auth_session is None:
                return None
            user = session.get(UserRecord, auth_session.user_id)
            if user is None:
                return None
            return {
                "session_id": auth_session.session_id,
                "user_id": user.user_id,
                "email": user.email,
                "csrf_token": auth_session.csrf_token,
            }
    except SQLAlchemyError:
        raise DatabaseUnavailable("The session store is unavailable") from None


def delete_auth_session(token_hash: str) -> None:
    initialize_database()
    try:
        with SessionFactory.begin() as session:
            session.execute(
                delete(AuthSessionRecord).where(
                    AuthSessionRecord.token_hash == token_hash
                )
            )
    except SQLAlchemyError:
        raise DatabaseUnavailable("The session could not be ended") from None


def initialize_database() -> None:
    global _database_initialized
    if _database_initialized:
        return
    with _initialization_lock:
        if _database_initialized:
            return
        try:
            Base.metadata.create_all(engine)
            for table_name in ("analyses", "comparisons"):
                inspector = inspect(engine)
                if table_name not in inspector.get_table_names():
                    continue
                columns = {
                    column["name"]
                    for column in inspector.get_columns(table_name)
                }
                if "owner_id" not in columns:
                    try:
                        with engine.begin() as connection:
                            connection.execute(text(
                                f"ALTER TABLE {table_name} "
                                "ADD COLUMN owner_id VARCHAR(36) "
                                "REFERENCES users(user_id)"
                            ))
                    except SQLAlchemyError:
                        updated_columns = {
                            column["name"]
                            for column in inspect(engine).get_columns(table_name)
                        }
                        if "owner_id" not in updated_columns:
                            raise
                with engine.begin() as connection:
                    connection.execute(text(
                        f"CREATE INDEX IF NOT EXISTS "
                        f"ix_{table_name}_owner_id ON {table_name}(owner_id)"
                    ))
            _database_initialized = True
        except SQLAlchemyError:
            raise DatabaseUnavailable(
                "Database initialization failed; verify DATABASE_URL"
            ) from None


def _record_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _record_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def save_analysis_record(record: dict) -> None:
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
                    owner_id=record.get("owner_id"),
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
            if record.get("owner_id") is not None:
                row.owner_id = record["owner_id"]
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Analysis metadata could not be saved to the database"
        ) from None


def list_analysis_records(owner_id: str) -> list[dict]:
    initialize_database()
    try:
        with SessionFactory() as session:
            rows = session.scalars(
                select(AnalysisRecord).order_by(
                    AnalysisRecord.processed_at.desc().nullslast()
                ).where(AnalysisRecord.owner_id == owner_id)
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
                    "owner_id": row.owner_id,
                }
                for row in rows
            ]
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Analysis records could not be read from the database"
        ) from None


def get_analysis_owner(job_id: str) -> str | None:
    initialize_database()
    try:
        with SessionFactory() as session:
            return session.scalar(
                select(AnalysisRecord.owner_id).where(
                    AnalysisRecord.job_id == job_id
                )
            )
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Analysis ownership could not be verified"
        ) from None


def get_comparison_owner(comparison_id: str) -> str | None:
    initialize_database()
    try:
        with SessionFactory() as session:
            return session.scalar(
                select(ComparisonRecord.owner_id).where(
                    ComparisonRecord.comparison_id == comparison_id
                )
            )
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Comparison ownership could not be verified"
        ) from None


def delete_analysis_record(job_id: str, owner_id: str) -> bool:
    initialize_database()
    try:
        with SessionFactory.begin() as session:
            row = session.scalar(
                select(AnalysisRecord).where(
                    AnalysisRecord.job_id == job_id,
                    AnalysisRecord.owner_id == owner_id,
                )
            )
            if row is None:
                return False
            session.delete(row)
            session.execute(
                delete(ComparisonRecord).where(
                    ComparisonRecord.owner_id == owner_id,
                    or_(
                        ComparisonRecord.earlier_job_id == job_id,
                        ComparisonRecord.later_job_id == job_id,
                    )
                )
            )
            return True
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Analysis metadata could not be deleted from the database"
        ) from None


def save_comparison_record(record: dict) -> None:
    initialize_database()
    try:
        with SessionFactory.begin() as session:
            session.add(ComparisonRecord(
                comparison_id=record["comparison_id"],
                earlier_job_id=record["earlier_job_id"],
                later_job_id=record["later_job_id"],
                created_at=_record_datetime(record["created_at"]),
                results=record["results"],
                owner_id=record["owner_id"],
            ))
    except SQLAlchemyError:
        raise DatabaseUnavailable(
            "Comparison metadata could not be saved to the database"
        ) from None
