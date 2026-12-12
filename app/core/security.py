from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db

TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,14}$")


def normalize_ticker(ticker: str) -> str:
    """Normalize user-supplied ticker symbols before validation/use."""
    return ticker.strip().upper()


def validate_ticker_syntax(ticker: str) -> str:
    """Reject impossible ticker strings before any data download is attempted."""
    normalized = normalize_ticker(ticker)
    if not TICKER_RE.match(normalized):
        raise ValueError(
            f"Invalid ticker symbol '{ticker}'. Use exchange-style symbols such as AAPL, MSFT, BRK-B, or BMW.DE."
        )
    return normalized


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("ascii"))


def _json_dumps(data: dict[str, Any]) -> bytes:
    return json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")


def hash_password(password: str) -> str:
    """PBKDF2 password hashing without requiring external auth packages."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_bytes(16)
    iterations = 260_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64url_encode(salt)}${_b64url_encode(digest)}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iterations_raw, salt_raw, digest_raw = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iterations_raw)
        salt = _b64url_decode(salt_raw)
        expected = _b64url_decode(digest_raw)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_token(
    user_id: int,
    email: str,
    settings: Settings,
    *,
    token_type: str,
    minutes: int,
) -> str:
    issued_at = int(time.time())
    expires_at = issued_at + int(minutes * 60)
    header = {"alg": settings.jwt_algorithm, "typ": "JWT"}
    payload = {"sub": str(user_id), "email": email, "iat": issued_at, "exp": expires_at, "type": token_type}
    signing_input = f"{_b64url_encode(_json_dumps(header))}.{_b64url_encode(_json_dumps(payload))}"
    signature = hmac.new(settings.jwt_secret_key.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def create_access_token(user_id: int, email: str, settings: Settings, *, minutes: int | None = None) -> str:
    return create_token(
        user_id,
        email,
        settings,
        token_type="access",
        minutes=minutes or settings.access_token_expire_minutes,
    )


def create_refresh_token(user_id: int, email: str, settings: Settings, *, minutes: int | None = None) -> str:
    return create_token(
        user_id,
        email,
        settings,
        token_type="refresh",
        minutes=minutes or settings.refresh_token_expire_minutes,
    )


def decode_token(token: str, settings: Settings, *, expected_type: str) -> dict[str, Any]:
    try:
        header_raw, payload_raw, signature_raw = token.split(".")
        signing_input = f"{header_raw}.{payload_raw}"
        expected = hmac.new(settings.jwt_secret_key.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
        actual = _b64url_decode(signature_raw)
        if not hmac.compare_digest(expected, actual):
            raise ValueError("Invalid token signature")
        payload = json.loads(_b64url_decode(payload_raw).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        if payload.get("type") != expected_type:
            raise ValueError("Invalid token type")
        return payload
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session") from exc


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    return decode_token(token, settings, expected_type="access")


def decode_refresh_token(token: str, settings: Settings) -> dict[str, Any]:
    return decode_token(token, settings, expected_type="refresh")


def extract_bearer_or_cookie_token(request: Request, settings: Settings) -> str | None:
    cookie_token = request.cookies.get(settings.auth_cookie_name)
    if cookie_token:
        return cookie_token
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header.split(" ", 1)[1].strip()
    return None


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    from app.database.models import User

    token = extract_bearer_or_cookie_token(request, settings)
    if not token:
        return None
    payload = decode_access_token(token, settings)
    user = db.get(User, int(payload["sub"]))
    if user is None:
        return None
    return user


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    user = get_current_user_optional(request, db, settings)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user


def get_current_user_for_analysis(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Require auth in production, while allowing unauthenticated test/demo runs when AUTH_REQUIRED=false."""
    user = get_current_user_optional(request, db, settings)
    if settings.auth_required and user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user
