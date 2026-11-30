import hashlib
import secrets
import time
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request, Response

from shared.common.config import Settings

ACCESS_COOKIE = "da_access"
REFRESH_COOKIE = "da_refresh"
CSRF_COOKIE = "da_csrf"
AUTH_PATH = "/api/v1/auth"
PASSWORD_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)


def now() -> int:
    return int(time.time())


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def token() -> str:
    return secrets.token_urlsafe(32)


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    return PASSWORD_HASHER.hash(token())


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return PASSWORD_HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def require_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin not in request.app.state.settings.cors_origins:
        raise HTTPException(403, "A trusted Origin header is required")


def require_csrf(request: Request, expected_digest: str) -> None:
    require_origin(request)
    header = request.headers.get("X-CSRF-Token", "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    if not header or len(header) > 128 or len(cookie) > 128 or not header.isascii() or not cookie.isascii():
        raise HTTPException(403, "CSRF validation failed")
    if not secrets.compare_digest(header, cookie) or not secrets.compare_digest(
        digest(header), expected_digest
    ):
        raise HTTPException(403, "CSRF validation failed")


def set_cookies(
    response: Response, settings: Settings, access: str, refresh: str, csrf: str,
    session_expires_at: int,
) -> None:
    remaining = max(0, session_expires_at - now())
    response.set_cookie(ACCESS_COOKIE, access, httponly=True, path="/api",
                        max_age=min(settings.access_ttl_seconds, remaining),
                        secure=settings.cookie_secure, samesite="lax")
    response.set_cookie(REFRESH_COOKIE, refresh, httponly=True, path=AUTH_PATH,
                        max_age=remaining, secure=settings.cookie_secure, samesite="lax")
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, path="/",
                        max_age=remaining, secure=settings.cookie_secure, samesite="lax")


def clear_cookies(response: Response, settings: Settings) -> None:
    for name, path, http_only in (
        (ACCESS_COOKIE, "/api", True), (REFRESH_COOKIE, AUTH_PATH, True), (CSRF_COOKIE, "/", False)
    ):
        response.delete_cookie(name, path=path, secure=settings.cookie_secure,
                               httponly=http_only, samesite="lax")
