"""Password hashing, JWT access/refresh token rotation, RBAC, and strict JWT tenant isolation."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuditLog, Company, CompanyStatus, User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


class AppError(HTTPException):
    """Structured application exception formatted into the uniform ErrorEnvelope."""

    def __init__(self, status_code: int, code: str, message: str, details: list | None = None):
        super().__init__(
            status_code=status_code,
            detail={"error": {"code": code, "message": message, "details": details or []}},
        )


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role.value,
        "company_id": str(user.company_id) if user.company_id is not None else None,
        "token_type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "TOKEN_EXPIRED", "Access token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_TOKEN", "Invalid authentication token") from exc

    if payload.get("token_type") != "access":
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_TOKEN_TYPE", "Expected an access token")
    return payload


@dataclass(frozen=True)
class TenantContext:
    user: User
    company_id: uuid.UUID
    company: Company
    role: UserRole


@dataclass(frozen=True)
class AuthContext:
    user: User
    role: UserRole
    company_id: uuid.UUID | None
    company: Company | None


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    if credentials is None or not credentials.credentials:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "NOT_AUTHENTICATED", "Bearer token required")

    payload = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(payload["sub"])
        token_role = UserRole(payload["role"])
    except (KeyError, ValueError) as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_CLAIMS", "Malformed token claims") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "USER_INACTIVE", "Account not found or inactive")
    if user.role != token_role:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "ROLE_MISMATCH", "Token role no longer matches account")

    raw_company_id = payload.get("company_id")
    if user.role == UserRole.SUPER_ADMIN:
        if raw_company_id is not None or user.company_id is not None:
            raise AppError(status.HTTP_403_FORBIDDEN, "INVALID_PLATFORM_IDENTITY", "Super Admin cannot hold tenant scope")
        return AuthContext(user=user, role=user.role, company_id=None, company=None)

    if not raw_company_id or user.company_id is None:
        raise AppError(status.HTTP_403_FORBIDDEN, "TENANT_REQUIRED", "Authenticated tenant context missing")
    try:
        token_company_id = uuid.UUID(str(raw_company_id))
    except ValueError as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_TENANT_CLAIM", "Invalid company claim") from exc

    if token_company_id != user.company_id:
        raise AppError(status.HTTP_403_FORBIDDEN, "TENANT_MISMATCH", "Token tenant claim mismatch")

    company = db.get(Company, token_company_id)
    if company is None or company.status != CompanyStatus.ACTIVE:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "COMPANY_NOT_ACTIVE",
            "Your organization account is suspended or deactivated",
        )
    return AuthContext(user=user, role=user.role, company_id=company.id, company=company)


def get_tenant_context(auth: AuthContext = Depends(get_auth_context)) -> TenantContext:
    """Strictly requires a tenant user and derives company_id solely from JWT claims."""
    if auth.role == UserRole.SUPER_ADMIN or auth.company_id is None or auth.company is None:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "TENANT_ONLY_ROUTE",
            "Platform Super Admin accounts cannot access company tenant routes",
        )
    return TenantContext(user=auth.user, company_id=auth.company_id, company=auth.company, role=auth.role)


def require_super_admin(auth: AuthContext = Depends(get_auth_context)) -> User:
    """Strictly restricts /api/v1/platform/* routes to SUPER_ADMIN with company_id=None."""
    if auth.role != UserRole.SUPER_ADMIN or auth.company_id is not None:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "SUPER_ADMIN_REQUIRED",
            "Super Admin role is required for platform administration routes",
        )
    return auth.user


def require_roles(*allowed_roles: UserRole):
    def _dep(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
        if ctx.role not in allowed_roles:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "INSUFFICIENT_ROLE",
                f"Role {ctx.role.value} is not permitted to perform this action",
            )
        return ctx

    return _dep


def record_audit_log(
    db: Session,
    *,
    actor: User,
    action: str,
    entity_type: str,
    entity_id: str | uuid.UUID,
    company_id: uuid.UUID | None = None,
    details: dict | None = None,
    request: Request | None = None,
) -> AuditLog:
    entry = AuditLog(
        company_id=company_id,
        actor_user_id=actor.id,
        actor_role=actor.role.value,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details=details or {},
        ip_address=request.client.host if request and request.client else None,
    )
    db.add(entry)
    return entry
