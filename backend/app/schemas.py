"""Consolidated Pydantic v2 schemas, uniform ErrorEnvelope, and pagination helpers."""

from datetime import date, datetime, time
from decimal import Decimal
import math
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import (
    AnnouncementScope,
    AttendanceStatus,
    AwardGrantMode,
    AwardTriggerSource,
    ChallengeProofType,
    ChallengeStatus,
    CompanyStatus,
    EvaluationPeriod,
    GoalPeriod,
    GoalScope,
    NotificationCategory,
    PermissionType,
    RequestStatus,
    SupportStatus,
    UserRole,
    WellnessDataSource,
    WellnessMetricType,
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


# --- Phase C: Wellness, Challenges & Awards ---
class WellnessGoalCreate(BaseModel):
    scope: GoalScope = GoalScope.COMPANY
    target_department_id: uuid.UUID | None = None
    target_employee_id: uuid.UUID | None = None
    metric_type: WellnessMetricType
    title: str = Field(min_length=2, max_length=120)
    target_value: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    unit: str = Field(min_length=1, max_length=30)
    period: GoalPeriod = GoalPeriod.DAILY
    window_start: time | None = None
    window_end: time | None = None
    effective_from: date | None = None
    effective_to: date | None = None


class WellnessGoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    target_value: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    window_start: time | None = None
    window_end: time | None = None
    is_active: bool | None = None
    effective_to: date | None = None


class WellnessGoalOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID | None
    is_global_template: bool
    scope: GoalScope
    target_department_id: uuid.UUID | None
    target_employee_id: uuid.UUID | None
    metric_type: WellnessMetricType
    title: str
    target_value: Decimal
    unit: str
    period: GoalPeriod
    window_start: time | None
    window_end: time | None
    is_active: bool
    effective_from: date
    effective_to: date | None


class WellnessEntryCreate(BaseModel):
    metric_type: WellnessMetricType
    value: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    unit: str = Field(min_length=1, max_length=30)
    data_source: WellnessDataSource = WellnessDataSource.MANUAL
    entry_date: date | None = None
    external_sync_id: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=500)


class WellnessEntryOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    employee_id: uuid.UUID
    goal_id: uuid.UUID | None
    metric_type: WellnessMetricType
    entry_date: date
    recorded_at: datetime
    value: Decimal
    unit: str
    data_source: WellnessDataSource
    external_sync_id: str | None
    target_snapshot: Decimal | None
    notes: str | None


class ChallengeTaskCreate(BaseModel):
    day_number: int = Field(gt=0)
    title: str = Field(min_length=2, max_length=160)
    description: str = ""
    proof_type: ChallengeProofType = ChallengeProofType.CHECKBOX
    target_config: dict = Field(default_factory=dict)
    reward_rules: dict = Field(default_factory=dict)


class ChallengeCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = ""
    duration_days: int = Field(gt=0)
    start_date: date
    end_date: date
    status: ChallengeStatus = ChallengeStatus.ACTIVE
    tasks: list[ChallengeTaskCreate] = Field(default_factory=list)


class ChallengeOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID | None
    is_global_template: bool
    title: str
    description: str
    duration_days: int
    start_date: date
    end_date: date
    status: ChallengeStatus


class AwardTierCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=80)
    rank_order: int = Field(default=1, ge=1)
    min_points_required: int = Field(default=0, ge=0)
    badge_color: str = "#94A3B8"
    icon_key: str = "silver-coin"


class AwardTierOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID | None
    is_global_template: bool
    code: str
    name: str
    rank_order: int
    min_points_required: int
    badge_color: str
    icon_key: str


class AwardRuleCreate(BaseModel):
    tier_id: uuid.UUID
    name: str = Field(min_length=2, max_length=150)
    description: str = ""
    trigger_source: AwardTriggerSource
    evaluation_period: EvaluationPeriod = EvaluationPeriod.DAILY
    target_scope: GoalScope = GoalScope.INDIVIDUAL
    threshold_config: dict = Field(default_factory=dict)
    points_value: int = Field(default=10, ge=0)
    reward_benefit_text: str | None = Field(default=None, max_length=300)
    auto_grant: bool = True


class AwardRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = None
    threshold_config: dict | None = None
    points_value: int | None = Field(default=None, ge=0)
    reward_benefit_text: str | None = Field(default=None, max_length=300)
    auto_grant: bool | None = None
    is_active: bool | None = None


class AwardRuleOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID | None
    is_global_template: bool
    tier_id: uuid.UUID
    name: str
    description: str
    trigger_source: AwardTriggerSource
    evaluation_period: EvaluationPeriod
    target_scope: GoalScope
    threshold_config: dict
    points_value: int
    reward_benefit_text: str | None
    auto_grant: bool
    is_active: bool


class AwardGrantOut(ORMModel):
    id: uuid.UUID
    company_id: uuid.UUID
    employee_id: uuid.UUID
    tier_id: uuid.UUID
    rule_id: uuid.UUID | None
    evaluation_period_key: str
    grant_mode: AwardGrantMode
    granted_by: uuid.UUID | None
    points_awarded: int
    reward_benefit_snapshot: str | None
    reason: str | None
    granted_at: datetime


class ManualAwardGrantRequest(BaseModel):
    tier_id: uuid.UUID
    target_scope: GoalScope = GoalScope.INDIVIDUAL
    employee_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    points_awarded: int = Field(default=25, ge=0)
    reward_benefit_snapshot: str | None = Field(default=None, max_length=300)
    reason: str = Field(min_length=2, max_length=500)
