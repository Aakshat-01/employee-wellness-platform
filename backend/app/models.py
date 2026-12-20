"""Consolidated SQLAlchemy 2.0 ORM models for Phase B (Tenancy, Auth, HR, Attendance, Leave, Permissions)."""

from datetime import date, datetime, time, timezone
from decimal import Decimal
from enum import Enum
import uuid

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CompanyStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DEACTIVATED = "DEACTIVATED"


class SupportStatus(str, Enum):
    NORMAL = "NORMAL"
    PRIORITY = "PRIORITY"
    ONBOARDING = "ONBOARDING"
    ESCALATED = "ESCALATED"


class UserRole(str, Enum):
    SUPER_ADMIN = "SUPER_ADMIN"
    COMPANY_ADMIN = "COMPANY_ADMIN"
    HR = "HR"
    MANAGER = "MANAGER"
    EMPLOYEE = "EMPLOYEE"


class AttendanceStatus(str, Enum):
    PRESENT = "PRESENT"
    LATE = "LATE"
    HALF_DAY = "HALF_DAY"
    ABSENT = "ABSENT"
    ON_LEAVE = "ON_LEAVE"


class RequestStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class PermissionType(str, Enum):
    LATE_ARRIVAL = "LATE_ARRIVAL"
    EARLY_DEPARTURE = "EARLY_DEPARTURE"
    SHORT_ABSENCE = "SHORT_ABSENCE"


class AnnouncementScope(str, Enum):
    COMPANY = "COMPANY"
    DEPARTMENT = "DEPARTMENT"


class NotificationCategory(str, Enum):
    LEAVE = "LEAVE"
    PERMISSION = "PERMISSION"
    WELLNESS = "WELLNESS"
    AWARD = "AWARD"
    ANNOUNCEMENT = "ANNOUNCEMENT"
    SYSTEM = "SYSTEM"


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"
    __table_args__ = (CheckConstraint("max_employees > 0", name="ck_plans_max_employees_pos"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    max_employees: Mapped[int] = mapped_column(Integer, nullable=False)
    default_features: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    companies: Mapped[list["Company"]] = relationship(back_populates="plan")


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (
        Index("ix_companies_status", "status"),
        Index("ix_companies_plan_id", "plan_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("subscription_plans.id"), nullable=False)
    status: Mapped[CompanyStatus] = mapped_column(
        SAEnum(CompanyStatus, name="company_status", native_enum=False, length=20),
        nullable=False,
        default=CompanyStatus.ACTIVE,
    )
    support_status: Mapped[SupportStatus] = mapped_column(
        SAEnum(SupportStatus, name="support_status", native_enum=False, length=20),
        nullable=False,
        default=SupportStatus.ONBOARDING,
    )
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    feature_flags: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    onboarding_token: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    onboarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    plan: Mapped["SubscriptionPlan"] = relationship(back_populates="companies")
    users: Mapped[list["User"]] = relationship(back_populates="company")


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("company_id", "name", name="uq_departments_company_name"),
        UniqueConstraint("company_id", "code", name="uq_departments_company_code"),
        Index("ix_departments_company_id", "company_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Designation(Base):
    __tablename__ = "designations"
    __table_args__ = (
        UniqueConstraint("company_id", "title", name="uq_designations_company_title"),
        Index("ix_designations_company_id", "company_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "(role = 'SUPER_ADMIN' AND company_id IS NULL) OR (role <> 'SUPER_ADMIN' AND company_id IS NOT NULL)",
            name="ck_users_role_company_isolation",
        ),
        Index(
            "uq_users_company_emp_code",
            "company_id",
            "employee_code",
            unique=True,
            postgresql_where=text("employee_code IS NOT NULL"),
        ),
        Index("ix_users_company_role", "company_id", "role"),
        Index("ix_users_manager_id", "manager_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="user_role", native_enum=False, length=24),
        nullable=False,
    )
    employee_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    designation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("designations.id", ondelete="SET NULL"), nullable=True)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    company: Mapped["Company | None"] = relationship(back_populates="users")
    department: Mapped["Department | None"] = relationship()
    designation: Mapped["Designation | None"] = relationship()
    manager: Mapped["User | None"] = relationship(remote_side=[id])


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_family", "family_id"),
        Index("ix_refresh_tokens_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("company_id", "employee_id", "attendance_date", name="uq_attendance_employee_day"),
        CheckConstraint("working_minutes IS NULL OR working_minutes >= 0", name="ck_attendance_working_minutes_nonneg"),
        CheckConstraint("check_out_at IS NULL OR check_out_at >= check_in_at", name="ck_attendance_checkout_after_checkin"),
        Index("ix_attendance_company_date", "company_id", "attendance_date"),
        Index("ix_attendance_employee_date", "company_id", "employee_id", "attendance_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    check_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    working_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[AttendanceStatus] = mapped_column(
        SAEnum(AttendanceStatus, name="attendance_status", native_enum=False, length=20),
        nullable=False,
        default=AttendanceStatus.PRESENT,
    )
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class LeaveType(Base):
    __tablename__ = "leave_types"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_leave_types_company_code"),
        Index("ix_leave_types_company", "company_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    annual_quota_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    requires_reason: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class LeaveBalance(Base):
    __tablename__ = "leave_balances"
    __table_args__ = (
        UniqueConstraint("company_id", "employee_id", "leave_type_id", "year", name="uq_leave_balance_emp_type_year"),
        CheckConstraint("used_days >= 0", name="ck_leave_balance_used_nonneg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    leave_type_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leave_types.id", ondelete="CASCADE"), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    used_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("days_count > 0", name="ck_leave_days_pos"),
        CheckConstraint("end_date >= start_date", name="ck_leave_dates_valid"),
        Index("ix_leave_requests_company_status", "company_id", "status"),
        Index("ix_leave_requests_emp", "company_id", "employee_id", "start_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    leave_type_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leave_types.id", ondelete="CASCADE"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_count: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[RequestStatus] = mapped_column(
        SAEnum(RequestStatus, name="leave_request_status", native_enum=False, length=20),
        nullable=False,
        default=RequestStatus.PENDING,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class PermissionRequest(Base):
    __tablename__ = "permission_requests"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_permission_duration_pos"),
        Index("ix_permission_requests_company_status", "company_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    request_type: Mapped[PermissionType] = mapped_column(
        SAEnum(PermissionType, name="permission_type", native_enum=False, length=24),
        nullable=False,
    )
    request_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[RequestStatus] = mapped_column(
        SAEnum(RequestStatus, name="permission_request_status", native_enum=False, length=20),
        nullable=False,
        default=RequestStatus.PENDING,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Holiday(Base):
    __tablename__ = "holidays"
    __table_args__ = (
        UniqueConstraint("company_id", "holiday_date", name="uq_holidays_company_date"),
        Index("ix_holidays_company", "company_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_optional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Announcement(Base):
    __tablename__ = "announcements"
    __table_args__ = (Index("ix_announcements_company_published", "company_id", "published_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    target_scope: Mapped[AnnouncementScope] = mapped_column(
        SAEnum(AnnouncementScope, name="announcement_scope", native_enum=False, length=20),
        nullable=False,
        default=AnnouncementScope.COMPANY,
    )
    target_department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    published_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "is_read", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[NotificationCategory] = mapped_column(
        SAEnum(NotificationCategory, name="notification_category", native_enum=False, length=24),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    link_target: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_company_created", "company_id", "created_at"),
        Index("ix_audit_logs_action", "action", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(30), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


# --- Phase C: Wellness, Challenges & Awards ---
class GoalScope(str, Enum):
    COMPANY = "COMPANY"
    DEPARTMENT = "DEPARTMENT"
    INDIVIDUAL = "INDIVIDUAL"


class WellnessMetricType(str, Enum):
    STEPS = "STEPS"
    SLEEP_HOURS = "SLEEP_HOURS"
    WATER_ML = "WATER_ML"
    WORKOUT_KCAL = "WORKOUT_KCAL"
    MEAL_BREAKFAST = "MEAL_BREAKFAST"
    MEAL_LUNCH = "MEAL_LUNCH"
    MEAL_DINNER = "MEAL_DINNER"


class GoalPeriod(str, Enum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"


class WellnessDataSource(str, Enum):
    AUTO_HEALTH_CONNECT = "AUTO_HEALTH_CONNECT"
    AUTO_DEVICE_SENSOR = "AUTO_DEVICE_SENSOR"
    MANUAL = "MANUAL"


class ChallengeStatus(str, Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"


class ChallengeProofType(str, Enum):
    CHECKBOX = "CHECKBOX"
    PHOTO = "PHOTO"
    DURATION_MINUTES = "DURATION_MINUTES"
    FASTING_HOURS = "FASTING_HOURS"
    JOURNAL_3 = "JOURNAL_3"
    APPRECIATION_TAG = "APPRECIATION_TAG"
    WALK_MEALS = "WALK_MEALS"


class EarnedCoinTier(str, Enum):
    NONE = "NONE"
    SILVER = "SILVER"
    GOLD = "GOLD"
    DIAMOND = "DIAMOND"


class AwardTriggerSource(str, Enum):
    WELLNESS_GOAL = "WELLNESS_GOAL"
    ATTENDANCE_STREAK = "ATTENDANCE_STREAK"
    CHALLENGE_TASK = "CHALLENGE_TASK"
    CHALLENGE_COMPLETION = "CHALLENGE_COMPLETION"
    MILESTONE = "MILESTONE"
    MANUAL = "MANUAL"


class EvaluationPeriod(str, Enum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"
    CHALLENGE = "CHALLENGE"
    ONE_TIME = "ONE_TIME"


class AwardGrantMode(str, Enum):
    AUTOMATIC = "AUTOMATIC"
    MANUAL = "MANUAL"


class WellnessGoal(Base):
    __tablename__ = "wellness_goals"
    __table_args__ = (
        CheckConstraint("target_value > 0", name="ck_wellness_goal_target_pos"),
        CheckConstraint(
            "(is_global_template = true AND company_id IS NULL) OR (is_global_template = false AND company_id IS NOT NULL)",
            name="ck_wellness_goals_template_scope",
        ),
        Index("ix_wellness_goals_company_active", "company_id", "is_active", "metric_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    is_global_template: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scope: Mapped[GoalScope] = mapped_column(
        SAEnum(GoalScope, name="goal_scope", native_enum=False, length=20),
        nullable=False,
        default=GoalScope.COMPANY,
    )
    target_department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=True)
    target_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    metric_type: Mapped[WellnessMetricType] = mapped_column(
        SAEnum(WellnessMetricType, name="wellness_metric_type", native_enum=False, length=24),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    target_value: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False)
    period: Mapped[GoalPeriod] = mapped_column(
        SAEnum(GoalPeriod, name="goal_period", native_enum=False, length=16),
        nullable=False,
        default=GoalPeriod.DAILY,
    )
    window_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    window_end: Mapped[time | None] = mapped_column(Time, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)


class WellnessEntry(Base):
    __tablename__ = "wellness_entries"
    __table_args__ = (
        CheckConstraint("value >= 0", name="ck_wellness_entry_value_nonneg"),
        Index(
            "uq_wellness_entry_external_sync",
            "company_id",
            "employee_id",
            "metric_type",
            "entry_date",
            "external_sync_id",
            unique=True,
            postgresql_where=text("external_sync_id IS NOT NULL"),
        ),
        Index("ix_wellness_entries_emp_date", "company_id", "employee_id", "entry_date", "metric_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    goal_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("wellness_goals.id", ondelete="SET NULL"), nullable=True)
    metric_type: Mapped[WellnessMetricType] = mapped_column(
        SAEnum(WellnessMetricType, name="wellness_entry_metric_type", native_enum=False, length=24),
        nullable=False,
    )
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    value: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False)
    data_source: Mapped[WellnessDataSource] = mapped_column(
        SAEnum(WellnessDataSource, name="wellness_data_source", native_enum=False, length=28),
        nullable=False,
    )
    external_sync_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    target_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)


class WellnessChallenge(Base):
    __tablename__ = "wellness_challenges"
    __table_args__ = (
        CheckConstraint("duration_days > 0", name="ck_challenge_duration_pos"),
        CheckConstraint(
            "(is_global_template = true AND company_id IS NULL) OR (is_global_template = false AND company_id IS NOT NULL)",
            name="ck_wellness_challenges_template_scope",
        ),
        Index("ix_wellness_challenges_company_status", "company_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    is_global_template: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[ChallengeStatus] = mapped_column(
        SAEnum(ChallengeStatus, name="challenge_status", native_enum=False, length=20),
        nullable=False,
        default=ChallengeStatus.ACTIVE,
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    tasks: Mapped[list["ChallengeTask"]] = relationship(back_populates="challenge", cascade="all, delete-orphan")


class ChallengeTask(Base):
    __tablename__ = "challenge_tasks"
    __table_args__ = (
        CheckConstraint("day_number > 0", name="ck_challenge_task_day_pos"),
        UniqueConstraint("challenge_id", "day_number", "title", name="uq_challenge_task_day_title"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    challenge_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("wellness_challenges.id", ondelete="CASCADE"), nullable=False)
    day_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    proof_type: Mapped[ChallengeProofType] = mapped_column(
        SAEnum(ChallengeProofType, name="challenge_proof_type", native_enum=False, length=24),
        nullable=False,
        default=ChallengeProofType.CHECKBOX,
    )
    target_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    reward_rules: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    challenge: Mapped["WellnessChallenge"] = relationship(back_populates="tasks")


class ChallengeParticipation(Base):
    __tablename__ = "challenge_participations"
    __table_args__ = (
        UniqueConstraint("company_id", "challenge_id", "employee_id", name="uq_challenge_participation"),
        CheckConstraint("total_points >= 0", name="ck_participation_points_nonneg"),
        CheckConstraint("current_streak >= 0", name="ck_participation_streak_nonneg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    challenge_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("wellness_challenges.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    total_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))


class ChallengeCompletion(Base):
    __tablename__ = "challenge_completions"
    __table_args__ = (
        UniqueConstraint("company_id", "participation_id", "task_id", "completion_date", name="uq_challenge_completion_once"),
        CheckConstraint("points_awarded >= 0", name="ck_completion_points_nonneg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    participation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("challenge_participations.id", ondelete="CASCADE"), nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("challenge_tasks.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    completion_date: Mapped[date] = mapped_column(Date, nullable=False)
    proof_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    proof_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    proof_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tagged_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    earned_tier: Mapped[EarnedCoinTier] = mapped_column(
        SAEnum(EarnedCoinTier, name="earned_coin_tier", native_enum=False, length=16),
        nullable=False,
        default=EarnedCoinTier.NONE,
    )
    points_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AwardTier(Base):
    __tablename__ = "award_tiers"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_award_tier_company_code"),
        Index(
            "uq_award_tier_global_code",
            "code",
            unique=True,
            postgresql_where=text("company_id IS NULL"),
        ),
        CheckConstraint(
            "(is_global_template = true AND company_id IS NULL) OR (is_global_template = false AND company_id IS NOT NULL)",
            name="ck_award_tiers_template_scope",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    is_global_template: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    rank_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    min_points_required: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    badge_color: Mapped[str] = mapped_column(String(20), nullable=False, default="#94A3B8")
    icon_key: Mapped[str] = mapped_column(String(40), nullable=False, default="silver-coin")


class AwardRule(Base):
    __tablename__ = "award_rules"
    __table_args__ = (
        CheckConstraint("points_value >= 0", name="ck_award_rule_points_nonneg"),
        CheckConstraint(
            "(is_global_template = true AND company_id IS NULL) OR (is_global_template = false AND company_id IS NOT NULL)",
            name="ck_award_rules_template_scope",
        ),
        Index("ix_award_rules_company_active", "company_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    is_global_template: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tier_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("award_tiers.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    trigger_source: Mapped[AwardTriggerSource] = mapped_column(
        SAEnum(AwardTriggerSource, name="award_trigger_source", native_enum=False, length=28),
        nullable=False,
    )
    evaluation_period: Mapped[EvaluationPeriod] = mapped_column(
        SAEnum(EvaluationPeriod, name="evaluation_period", native_enum=False, length=20),
        nullable=False,
        default=EvaluationPeriod.DAILY,
    )
    target_scope: Mapped[GoalScope] = mapped_column(
        SAEnum(GoalScope, name="award_target_scope", native_enum=False, length=20),
        nullable=False,
        default=GoalScope.INDIVIDUAL,
    )
    threshold_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    points_value: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    reward_benefit_text: Mapped[str | None] = mapped_column(String(300), nullable=True)
    auto_grant: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class AwardGrant(Base):
    __tablename__ = "award_grants"
    __table_args__ = (
        CheckConstraint("points_awarded >= 0", name="ck_award_grant_points_nonneg"),
        Index(
            "uq_award_grants_idempotent",
            "company_id",
            "employee_id",
            "rule_id",
            "evaluation_period_key",
            unique=True,
            postgresql_where=text("rule_id IS NOT NULL"),
        ),
        Index("ix_award_grants_emp", "company_id", "employee_id", "granted_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    tier_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("award_tiers.id", ondelete="CASCADE"), nullable=False)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("award_rules.id", ondelete="SET NULL"), nullable=True)
    evaluation_period_key: Mapped[str] = mapped_column(String(64), nullable=False)
    grant_mode: Mapped[AwardGrantMode] = mapped_column(
        SAEnum(AwardGrantMode, name="award_grant_mode", native_enum=False, length=16),
        nullable=False,
    )
    granted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    points_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reward_benefit_snapshot: Mapped[str | None] = mapped_column(String(300), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class EmployeePointsLedger(Base):
    __tablename__ = "employee_points_ledger"
    __table_args__ = (
        UniqueConstraint("company_id", "employee_id", "source_type", "source_id", name="uq_points_ledger_source"),
        Index("ix_points_ledger_emp", "company_id", "employee_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    streak_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

