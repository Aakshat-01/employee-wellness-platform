"""Consolidated Pydantic v2 schemas, uniform ErrorEnvelope, and pagination helpers."""

from datetime import date, datetime, time
from decimal import Decimal
import math
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import (
    AnnouncementScope,
    AttendanceStatus,
    CompanyStatus,
    NotificationCategory,
    PermissionType,
    RequestStatus,
    SupportStatus,
    UserRole,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Error & Pagination Envelopes ---
class ErrorBody(BaseModel):
    code: str
    message: str
    details: list = Field(default_factory=list)


class ErrorEnvelope(BaseModel):
    error: ErrorBody


class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    total_pages: int


def build_paginated(items: list, total: int, page: int, page_size: int) -> dict:
    total_pages = max(1, math.ceil(total / page_size)) if page_size > 0 else 1
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


# --- Auth ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class UserSummary(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID | None
    email: EmailStr
    full_name: str
    role: UserRole
    employee_code: str | None
    department_id: uuid.UUID | None
    designation_id: uuid.UUID | None
    manager_id: uuid.UUID | None
    is_active: bool


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserSummary


class MeResponse(BaseModel):
    user: UserSummary
    company_name: str | None = None
    company_status: CompanyStatus | None = None
    timezone: str | None = None
    feature_flags: dict = Field(default_factory=dict)


# --- Platform Super Admin ---
class PlanCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=100)
    max_employees: int = Field(gt=0)
    default_features: dict = Field(default_factory=dict)


class PlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    max_employees: int | None = Field(default=None, gt=0)
    default_features: dict | None = None
    is_active: bool | None = None


class PlanOut(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    max_employees: int
    default_features: dict
    is_active: bool
    created_at: datetime


class CompanyOnboardRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    plan_id: uuid.UUID
    timezone: str = Field(default="UTC", max_length=64)
    feature_flags: dict | None = None
    admin_email: EmailStr
    admin_full_name: str = Field(min_length=2, max_length=150)
    admin_password: str = Field(min_length=8, max_length=128)
    default_leave_types: list[dict] | None = None


class CompanyUpdateRequest(BaseModel):
    plan_id: uuid.UUID | None = None
    status: CompanyStatus | None = None
    support_status: SupportStatus | None = None
    feature_flags: dict | None = None
    timezone: str | None = Field(default=None, max_length=64)


class CompanyOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    plan_id: uuid.UUID
    status: CompanyStatus
    support_status: SupportStatus
    timezone: str
    feature_flags: dict
    onboarding_token: str | None
    onboarded_at: datetime
    employee_count: int = 0


# --- Tenant HR & Org ---
class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=2, max_length=30)


class DepartmentOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    name: str
    code: str


class DesignationCreate(BaseModel):
    title: str = Field(min_length=2, max_length=100)


class DesignationOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    title: str


class EmployeeCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.EMPLOYEE
    employee_code: str | None = Field(default=None, max_length=40)
    department_id: uuid.UUID | None = None
    designation_id: uuid.UUID | None = None
    manager_id: uuid.UUID | None = None


class EmployeeUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role: UserRole | None = None
    employee_code: str | None = Field(default=None, max_length=40)
    department_id: uuid.UUID | None = None
    designation_id: uuid.UUID | None = None
    manager_id: uuid.UUID | None = None
    is_active: bool | None = None


class HolidayCreate(BaseModel):
    holiday_date: date
    name: str = Field(min_length=2, max_length=120)
    is_optional: bool = False


class HolidayOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    holiday_date: date
    name: str
    is_optional: bool


class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    body: str = Field(min_length=2)
    target_scope: AnnouncementScope = AnnouncementScope.COMPANY
    target_department_id: uuid.UUID | None = None


class AnnouncementOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    title: str
    body: str
    target_scope: AnnouncementScope
    target_department_id: uuid.UUID | None
    published_by: uuid.UUID
    published_at: datetime


class NotificationOut(ORMModel):
    id: uuid.UUID
    category: NotificationCategory
    title: str
    body: str
    link_target: str | None
    is_read: bool
    created_at: datetime


# --- Attendance, Leave & Permissions ---
class CheckInRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=500)


class CheckOutRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=500)


class AttendanceOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    employee_id: uuid.UUID
    attendance_date: date
    check_in_at: datetime
    check_out_at: datetime | None
    working_minutes: int | None
    status: AttendanceStatus
    notes: str | None


class LeavePolicyCreate(BaseModel):
    code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=80)
    annual_quota_days: Decimal = Field(gt=0, max_digits=5, decimal_places=2)
    requires_reason: bool = True


class LeavePolicyOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    annual_quota_days: Decimal
    requires_reason: bool
    is_active: bool


class LeaveBalanceOut(ORMModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    leave_type_id: uuid.UUID
    leave_type_code: str | None = None
    leave_type_name: str | None = None
    year: int
    allocated_days: Decimal
    used_days: Decimal
    remaining_days: Decimal


class LeaveRequestCreate(BaseModel):
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    reason: str = Field(min_length=2, max_length=1000)


class RequestDecisionBody(BaseModel):
    action: str = Field(pattern=r"^(APPROVE|REJECT)$")
    review_note: str | None = Field(default=None, max_length=500)


class LeaveRequestOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    employee_id: uuid.UUID
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    days_count: Decimal
    reason: str
    status: RequestStatus
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_note: str | None
    created_at: datetime


class PermissionRequestCreate(BaseModel):
    request_type: PermissionType
    request_date: date
    start_time: time
    end_time: time
    reason: str = Field(min_length=2, max_length=1000)


class PermissionRequestOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    employee_id: uuid.UUID
    request_type: PermissionType
    request_date: date
    start_time: time
    end_time: time
    duration_minutes: int
    reason: str
    status: RequestStatus
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_note: str | None
    created_at: datetime


class AuditLogOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID | None
    actor_user_id: uuid.UUID
    actor_role: str
    action: str
    entity_type: str
    entity_id: str
    details: dict
    ip_address: str | None
    created_at: datetime
