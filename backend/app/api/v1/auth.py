from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import auth_rate_limiter, client_key_from_request
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.database.session import get_db
from app.models.auth import PasswordResetToken, User, UserSession, UserSettings
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserResponse,
)
from app.security.deps import get_current_user, record_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key="devmind_access_token",
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key="devmind_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


def _user_to_schema(u: User) -> UserResponse:
    return UserResponse(
        id=u.id,
        email=u.email,
        username=u.username,
        full_name=u.full_name,
        role=u.role,
        is_active=u.is_active,
        created_at=u.created_at,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    await auth_rate_limiter.check(client_key_from_request(request, "register"))
    existing = db.execute(
        select(User).where(or_(User.email == body.email.lower(), User.username == body.username))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already registered",
        )

    user = User(
        email=body.email.lower(),
        username=body.username,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.flush()
    db.add(UserSettings(user_id=user.id))

    session = UserSession(
        user_id=user.id,
        refresh_token_hash="pending",
        user_agent=request.headers.get("user-agent", "")[:500],
        ip_address=request.client.host if request.client else "",
        expires_at=datetime.now(timezone.utc) + timedelta(days=get_settings().REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session)
    db.flush()

    refresh_tok, refresh_hash, refresh_exp = create_refresh_token(user.id, session.id)
    session.refresh_token_hash = refresh_hash
    session.expires_at = refresh_exp
    access_tok = create_access_token(user.id, session.id)

    db.commit()
    db.refresh(user)
    _set_auth_cookies(response, access_tok, refresh_tok)
    record_audit(db, "auth.register", user_id=user.id, request=request)
    return AuthResponse(
        user=_user_to_schema(user),
        access_token=access_tok,
        expires_in_seconds=get_settings().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    await auth_rate_limiter.check(client_key_from_request(request, "login"))
    ident = body.email_or_username.strip()
    user = db.execute(
        select(User).where(or_(User.email == ident.lower(), User.username == ident))
    ).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    session = UserSession(
        user_id=user.id,
        refresh_token_hash="pending",
        user_agent=request.headers.get("user-agent", "")[:500],
        ip_address=request.client.host if request.client else "",
        expires_at=datetime.now(timezone.utc) + timedelta(days=get_settings().REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session)
    db.flush()
    refresh_tok, refresh_hash, refresh_exp = create_refresh_token(user.id, session.id)
    session.refresh_token_hash = refresh_hash
    session.expires_at = refresh_exp
    access_tok = create_access_token(user.id, session.id)

    db.commit()
    _set_auth_cookies(response, access_tok, refresh_tok)
    record_audit(db, "auth.login", user_id=user.id, request=request)
    return AuthResponse(
        user=_user_to_schema(user),
        access_token=access_tok,
        expires_in_seconds=get_settings().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=AuthResponse)
async def refresh_session(
    request: Request,
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias="devmind_refresh_token"),
    db: Session = Depends(get_db),
):
    if not refresh_cookie:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")
    try:
        payload = decode_token(refresh_cookie, expected_type="refresh")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    session = db.execute(
        select(UserSession).where(
            UserSession.id == payload.get("sid"),
            UserSession.refresh_token_hash == hash_token(refresh_cookie),
            UserSession.revoked_at.is_(None),
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session invalid or revoked")

    user = db.execute(select(User).where(User.id == session.user_id)).scalar_one()
    new_refresh, new_hash, new_exp = create_refresh_token(user.id, session.id)
    session.refresh_token_hash = new_hash
    session.expires_at = new_exp
    access_tok = create_access_token(user.id, session.id)
    db.commit()
    _set_auth_cookies(response, access_tok, new_refresh)
    return AuthResponse(
        user=_user_to_schema(user),
        access_token=access_tok,
        expires_in_seconds=get_settings().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.execute(
            select(UserSession).where(
                UserSession.user_id == current_user.id,
                UserSession.revoked_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    now = datetime.now(timezone.utc)
    for s in sessions:
        s.revoked_at = now
    db.commit()
    response.delete_cookie("devmind_access_token")
    response.delete_cookie("devmind_refresh_token")
    record_audit(db, "auth.logout", user_id=current_user.id, request=request)
    return {"logged_out": True}


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    await auth_rate_limiter.check(client_key_from_request(request, "forgot_password"))
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if user:
        raw_token = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            )
        )
        db.commit()
        record_audit(db, "auth.forgot_password", user_id=user.id, request=request)
        # In development without SMTP configured, return reset token status without leaking to others in prod
        if get_settings().APP_ENV == "development":
            return {
                "message": "If the email exists, password reset instructions have been issued.",
                "dev_reset_token": raw_token,
            }
    return {"message": "If the email exists, password reset instructions have been issued."}


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    await auth_rate_limiter.check(client_key_from_request(request, "reset_password"))
    token_row = db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_token(body.token),
            PasswordResetToken.used_at.is_(None),
        )
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if token_row is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or used reset token")
    exp = token_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token expired")

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one()
    user.password_hash = hash_password(body.new_password)
    token_row.used_at = now
    db.commit()
    record_audit(db, "auth.reset_password", user_id=user.id, request=request)
    return {"message": "Password reset successful"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return _user_to_schema(current_user)
