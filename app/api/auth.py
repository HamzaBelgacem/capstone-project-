from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    get_current_user,
    get_current_user_optional,
    hash_password,
    verify_password,
)
from app.database.models import User
from app.database.session import get_db
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, UserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        risk_level=user.risk_level,
        created_at=user.created_at,
    )


def _set_auth_cookies(response: Response, user: User, settings: Settings) -> None:
    access_token = create_access_token(user.id, user.email, settings)
    refresh_token = create_refresh_token(user.id, user.email, settings)
    response.set_cookie(
        settings.auth_cookie_name,
        access_token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    response.set_cookie(
        settings.refresh_cookie_name,
        refresh_token,
        max_age=settings.refresh_token_expire_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/api/auth/refresh",
    )


def _delete_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(settings.auth_cookie_name, path="/")
    response.delete_cookie(settings.refresh_cookie_name, path="/api/auth/refresh")


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email already registered")

    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    user = User(
        email=payload.email,
        password_hash=password_hash,
        display_name=payload.display_name,
        risk_level=payload.risk_level,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    _set_auth_cookies(response, user, settings)
    return AuthResponse(user=_user_response(user), access_token_expires_minutes=settings.access_token_expire_minutes)


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    _set_auth_cookies(response, user, settings)
    return AuthResponse(user=_user_response(user), access_token_expires_minutes=settings.access_token_expire_minutes)


@router.post("/logout")
def logout(response: Response, settings: Settings = Depends(get_settings)) -> dict:
    _delete_auth_cookies(response, settings)
    return {"ok": True}


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return _user_response(current_user)


@router.post("/refresh", response_model=AuthResponse)
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session required")
    payload = decode_refresh_token(refresh_token, settings)
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User no longer exists")
    _set_auth_cookies(response, user, settings)
    return AuthResponse(
        user=_user_response(user),
        access_token_expires_minutes=settings.access_token_expire_minutes,
    )


@router.get("/status")
def auth_status(current_user: User | None = Depends(get_current_user_optional)) -> dict:
    return {"authenticated": current_user is not None, "user_id": current_user.id if current_user else None}
