"""Authentication router: login, rotating refresh tokens with reuse detection, logout, and /me."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Company, CompanyStatus, RefreshToken, User, UserRole
from app.schemas import LoginRequest, LogoutRequest, MeResponse, RefreshRequest, TokenPairResponse, UserSummary
from app.security import (
    AppError,
    AuthContext,
    create_access_token,
    generate_refresh_token,
    get_auth_context,
    hash_token,
    record_audit_log,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def _issue_token_pair(db: Session, user: User, family_id=None) -> TokenPairResponse:
    import uuid as _uuid

    raw_refresh = generate_refresh_token()
    fam = family_id or _uuid.uuid4()
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        family_id=fam,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(rt)
    db.commit()
    return TokenPairResponse(
        access_token=create_access_token(user),
        refresh_token=raw_refresh,
        user=UserSummary.model_validate(user),
    )


@router.post("/login", response_model=TokenPairResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "Invalid email or password")
    if not user.is_active:
        raise AppError(status.HTTP_403_FORBIDDEN, "USER_INACTIVE", "User account is deactivated")

    if user.role != UserRole.SUPER_ADMIN:
        company = db.get(Company, user.company_id) if user.company_id else None
        if company is None or company.status != CompanyStatus.ACTIVE:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "COMPANY_NOT_ACTIVE",
                "Your company account is suspended or deactivated",
            )

    record_audit_log(
        db,
        actor=user,
        action="AUTH_LOGIN",
        entity_type="User",
        entity_id=user.id,
        company_id=user.company_id,
        request=request,
    )
    return _issue_token_pair(db, user)


@router.post("/refresh", response_model=TokenPairResponse)
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)):
    token_hash = hash_token(payload.refresh_token)
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    now = datetime.now(timezone.utc)

    if rt is None:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_REFRESH_TOKEN", "Refresh token is invalid")

    if rt.revoked_at is not None:
        # Reuse detected: revoke entire token family immediately
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise AppError(status.HTTP_401_UNAUTHORIZED, "REFRESH_TOKEN_REUSED", "Refresh token reuse detected; session revoked")

    if rt.expires_at <= now:
        rt.revoked_at = now
        db.commit()
        raise AppError(status.HTTP_401_UNAUTHORIZED, "REFRESH_TOKEN_EXPIRED", "Refresh token has expired")

    user = db.get(User, rt.user_id)
    if user is None or not user.is_active:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "USER_INACTIVE", "User account is inactive")

    if user.role != UserRole.SUPER_ADMIN:
        company = db.get(Company, user.company_id) if user.company_id else None
        if company is None or company.status != CompanyStatus.ACTIVE:
            raise AppError(status.HTTP_403_FORBIDDEN, "COMPANY_NOT_ACTIVE", "Company is not active")

    rt.revoked_at = now
    return _issue_token_pair(db, user, family_id=rt.family_id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: LogoutRequest | None = None,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    if payload and payload.refresh_token:
        rt = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_token(payload.refresh_token),
                RefreshToken.user_id == auth.user.id,
            )
        )
        if rt:
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
            )
    else:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == auth.user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeResponse)
def me(auth: AuthContext = Depends(get_auth_context)):
    return MeResponse(
        user=UserSummary.model_validate(auth.user),
        company_name=auth.company.name if auth.company else None,
        company_status=auth.company.status if auth.company else None,
        timezone=auth.company.timezone if auth.company else None,
        feature_flags=auth.company.feature_flags if auth.company else {},
    )
