import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.database import (
    DatabaseUnavailable,
    create_auth_session,
    create_user,
    delete_auth_session,
    find_auth_session,
    find_user_by_email,
)


router = APIRouter(prefix="/api/auth", tags=["Authentication"])
password_hasher = PasswordHasher()
DUMMY_PASSWORD_HASH = password_hasher.hash(secrets.token_urlsafe(32))
SESSION_COOKIE_NAME = "ndvixplorer_session"
SESSION_MAX_AGE = 7 * 24 * 60 * 60
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
COOKIE_SECURE = os.environ.get("AUTH_COOKIE_SECURE", "").strip().lower() in {
    "1",
    "true",
    "yes",
}
if APP_ENV in {"production", "prod"} and not COOKIE_SECURE:
    raise RuntimeError("AUTH_COOKIE_SECURE=true is required in production")


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    email: str
    token_hash: str
    csrf_token: str


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _allowed_origins() -> set[str]:
    configured = os.environ.get(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174,"
        "http://localhost:5175,http://127.0.0.1:5175",
    )
    return {
        origin.strip()
        for origin in configured.split(",")
        if origin.strip()
    }


def _validate_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in _allowed_origins():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Request origin is not allowed",
        )


def _issue_session(response: Response, user: dict) -> dict:
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    create_auth_session(
        user_id=user["user_id"],
        token_hash=_token_hash(token),
        csrf_token=csrf_token,
        expires_at=datetime.now(timezone.utc)
        + timedelta(seconds=SESSION_MAX_AGE),
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return {
        "user": {
            "id": user["user_id"],
            "email": user["email"],
        },
        "csrf_token": csrf_token,
    }


def get_current_auth(request: Request) -> AuthContext:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in to continue",
        )
    token_hash = _token_hash(token)
    try:
        session = find_auth_session(token_hash)
    except DatabaseUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication storage is unavailable",
        ) from None
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again",
        )
    return AuthContext(
        user_id=session["user_id"],
        email=session["email"],
        token_hash=token_hash,
        csrf_token=session["csrf_token"],
    )


def require_csrf(
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
) -> AuthContext:
    _validate_origin(request)
    provided_token = request.headers.get("x-csrf-token", "")
    if not provided_token or not hmac.compare_digest(
        provided_token,
        auth.csrf_token,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token",
        )
    return auth


def _auth_storage_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Authentication storage is unavailable",
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    credentials: Credentials,
    request: Request,
    response: Response,
):
    _validate_origin(request)
    try:
        user = create_user(
            credentials.email,
            password_hasher.hash(credentials.password),
        )
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists",
            )
        return _issue_session(response, user)
    except DatabaseUnavailable:
        raise _auth_storage_error() from None


@router.post("/login")
def login(
    credentials: Credentials,
    request: Request,
    response: Response,
):
    _validate_origin(request)
    try:
        user = find_user_by_email(credentials.email)
        stored_hash = (
            user["password_hash"]
            if user is not None
            else DUMMY_PASSWORD_HASH
        )
        try:
            password_is_valid = password_hasher.verify(
                stored_hash,
                credentials.password,
            )
        except (InvalidHashError, VerificationError, VerifyMismatchError):
            password_is_valid = False

        if user is None or not password_is_valid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email or password is incorrect",
            )
        return _issue_session(response, user)
    except DatabaseUnavailable:
        raise _auth_storage_error() from None


@router.get("/me")
def current_user(auth: AuthContext = Depends(get_current_auth)):
    return {
        "user": {
            "id": auth.user_id,
            "email": auth.email,
        },
        "csrf_token": auth.csrf_token,
    }


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    auth: AuthContext = Depends(require_csrf),
):
    try:
        delete_auth_session(auth.token_hash)
    except DatabaseUnavailable:
        raise _auth_storage_error() from None
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )
    return None
