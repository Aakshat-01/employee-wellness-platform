"""Tenant-scoped HR, employee directory, organization, holiday, announcement, notification & audit routes."""

from datetime import date, datetime, timezone
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Announcement,
    AnnouncementScope,
    AttendanceRecord,
    AuditLog,
    Department,
    Designation,
    Holiday,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
    Notification,
    NotificationCategory,
    PermissionRequest,
    RequestStatus,
    SubscriptionPlan,
    User,
    UserRole,
)
from app.schemas import (
    AnnouncementCreate,
    AnnouncementOut,
    AuditLogOut,
    DepartmentCreate,
    DepartmentOut,
    DesignationCreate,
    DesignationOut,
    EmployeeCreate,
    EmployeeUpdate,
    HolidayCreate,
    HolidayOut,
    NotificationOut,
    PaginatedResponse,
    UserSummary,
    build_paginated,
)
from app.security import AppError, TenantContext, get_tenant_context, hash_password, record_audit_log, require_roles

router = APIRouter(tags=["Tenant HR & Organization"])


def _validate_tenant_fk(db: Session, model, obj_id: uuid.UUID | None, company_id: uuid.UUID, label: str) -> None:
    if obj_id is None:
        return
    rec = db.scalar(select(model).where(model.id == obj_id, model.company_id == company_id))
    if rec is None:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_TENANT_REFERENCE", f"{label} not found in your company")


@router.get("/dashboard/summary")
def dashboard_summary(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).date()
    emp_count = db.scalar(select(func.count(User.id)).where(User.company_id == ctx.company_id, User.is_active.is_(True))) or 0
    present_today = (
        db.scalar(
            select(func.count(AttendanceRecord.id)).where(
                AttendanceRecord.company_id == ctx.company_id,
                AttendanceRecord.attendance_date == today,
            )
        )
        or 0
    )

    leave_stmt = select(func.count(LeaveRequest.id)).where(
        LeaveRequest.company_id == ctx.company_id, LeaveRequest.status == RequestStatus.PENDING
    )
    perm_stmt = select(func.count(PermissionRequest.id)).where(
        PermissionRequest.company_id == ctx.company_id, PermissionRequest.status == RequestStatus.PENDING
    )
    if ctx.role == UserRole.EMPLOYEE:
        leave_stmt = leave_stmt.where(LeaveRequest.employee_id == ctx.user.id)
        perm_stmt = perm_stmt.where(PermissionRequest.employee_id == ctx.user.id)
    elif ctx.role == UserRole.MANAGER:
        sub_ids = select(User.id).where(User.company_id == ctx.company_id, User.manager_id == ctx.user.id)
        leave_stmt = leave_stmt.where(or_(LeaveRequest.employee_id.in_(sub_ids), LeaveRequest.employee_id == ctx.user.id))
        perm_stmt = perm_stmt.where(
            or_(PermissionRequest.employee_id.in_(sub_ids), PermissionRequest.employee_id == ctx.user.id)
        )

    return {
        "company_name": ctx.company.name,
        "role": ctx.role.value,
        "active_employees": emp_count,
        "present_today": present_today,
        "pending_leave_requests": db.scalar(leave_stmt) or 0,
        "pending_permission_requests": db.scalar(perm_stmt) or 0,
    }


@router.get("/employees", response_model=PaginatedResponse)
def list_employees(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    department_id: uuid.UUID | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    sort_by: str = Query("full_name", pattern="^(full_name|created_at)$"),
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    stmt = select(User).where(User.company_id == ctx.company_id)
    if ctx.role == UserRole.EMPLOYEE:
        stmt = stmt.where(User.id == ctx.user.id)
    elif ctx.role == UserRole.MANAGER:
        stmt = stmt.where(or_(User.id == ctx.user.id, User.manager_id == ctx.user.id))

    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern), User.employee_code.ilike(pattern)))
    if department_id:
        stmt = stmt.where(User.department_id == department_id)
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    col = User.full_name if sort_by == "full_name" else User.created_at
    order_expr = col.asc() if sort_dir == "asc" else col.desc()
    users = db.scalars(stmt.order_by(order_expr).offset((page - 1) * page_size).limit(page_size)).all()
    return build_paginated([UserSummary.model_validate(u) for u in users], total, page, page_size)


@router.post("/employees", response_model=UserSummary, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    if payload.role == UserRole.SUPER_ADMIN:
        raise AppError(status.HTTP_403_FORBIDDEN, "ROLE_NOT_ALLOWED", "Cannot create Super Admin inside a company")
    if payload.role == UserRole.COMPANY_ADMIN and ctx.role != UserRole.COMPANY_ADMIN:
        raise AppError(status.HTTP_403_FORBIDDEN, "ADMIN_ONLY", "Only Company Admin can assign Company Admin role")
    if db.scalar(select(User.id).where(User.email == payload.email.lower())):
        raise AppError(status.HTTP_409_CONFLICT, "EMAIL_EXISTS", "Email already registered")

    plan = db.get(SubscriptionPlan, ctx.company.plan_id)
    current_count = db.scalar(select(func.count(User.id)).where(User.company_id == ctx.company_id)) or 0
    if plan and current_count >= plan.max_employees:
        raise AppError(status.HTTP_400_BAD_REQUEST, "PLAN_LIMIT_REACHED", "Company employee limit reached for current plan")

    _validate_tenant_fk(db, Department, payload.department_id, ctx.company_id, "Department")
    _validate_tenant_fk(db, Designation, payload.designation_id, ctx.company_id, "Designation")
    _validate_tenant_fk(db, User, payload.manager_id, ctx.company_id, "Reporting manager")

    emp = User(
        company_id=ctx.company_id,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        employee_code=payload.employee_code,
        department_id=payload.department_id,
        designation_id=payload.designation_id,
        manager_id=payload.manager_id,
    )
    db.add(emp)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DUPLICATE_EMPLOYEE", "Duplicate email or employee code") from exc

    year = date.today().year
    for lt in db.scalars(select(LeaveType).where(LeaveType.company_id == ctx.company_id, LeaveType.is_active.is_(True))).all():
        db.add(
            LeaveBalance(
                company_id=ctx.company_id,
                employee_id=emp.id,
                leave_type_id=lt.id,
                year=year,
                allocated_days=lt.annual_quota_days,
            )
        )

    record_audit_log(
        db,
        actor=ctx.user,
        action="EMPLOYEE_CREATED",
        entity_type="User",
        entity_id=emp.id,
        company_id=ctx.company_id,
        details={"email": emp.email, "role": emp.role.value},
        request=request,
    )
    db.commit()
    db.refresh(emp)
    return UserSummary.model_validate(emp)


@router.get("/employees/{employee_id}", response_model=UserSummary)
def get_employee(
    employee_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    emp = db.scalar(select(User).where(User.id == employee_id, User.company_id == ctx.company_id))
    if emp is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "EMPLOYEE_NOT_FOUND", "Employee not found")
    if ctx.role == UserRole.EMPLOYEE and emp.id != ctx.user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "INSUFFICIENT_ROLE", "Employees can view only their own profile")
    if ctx.role == UserRole.MANAGER and emp.id != ctx.user.id and emp.manager_id != ctx.user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "INSUFFICIENT_ROLE", "Managers can view only direct reports")
    return UserSummary.model_validate(emp)


@router.patch("/employees/{employee_id}", response_model=UserSummary)
def update_employee(
    employee_id: uuid.UUID,
    payload: EmployeeUpdate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    emp = db.scalar(select(User).where(User.id == employee_id, User.company_id == ctx.company_id))
    if emp is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "EMPLOYEE_NOT_FOUND", "Employee not found")
    if payload.role == UserRole.SUPER_ADMIN:
        raise AppError(status.HTTP_403_FORBIDDEN, "ROLE_NOT_ALLOWED", "Cannot assign Super Admin role")
    if payload.role == UserRole.COMPANY_ADMIN and ctx.role != UserRole.COMPANY_ADMIN:
        raise AppError(status.HTTP_403_FORBIDDEN, "ADMIN_ONLY", "Only Company Admin can assign Company Admin role")

    _validate_tenant_fk(db, Department, payload.department_id, ctx.company_id, "Department")
    _validate_tenant_fk(db, Designation, payload.designation_id, ctx.company_id, "Designation")
    if payload.manager_id == emp.id:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_MANAGER", "Employee cannot report to themselves")
    _validate_tenant_fk(db, User, payload.manager_id, ctx.company_id, "Reporting manager")

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(emp, k, v)
    record_audit_log(
        db,
        actor=ctx.user,
        action="EMPLOYEE_UPDATED",
        entity_type="User",
        entity_id=emp.id,
        company_id=ctx.company_id,
        details={k: str(v) for k, v in updates.items()},
        request=request,
    )
    db.commit()
    db.refresh(emp)
    return UserSummary.model_validate(emp)


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return db.scalars(select(Department).where(Department.company_id == ctx.company_id).order_by(Department.name)).all()


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    dept = Department(company_id=ctx.company_id, name=payload.name, code=payload.code.upper())
    db.add(dept)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DEPARTMENT_EXISTS", "Department name or code already exists") from exc
    db.refresh(dept)
    return dept


@router.get("/designations", response_model=list[DesignationOut])
def list_designations(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return db.scalars(select(Designation).where(Designation.company_id == ctx.company_id).order_by(Designation.title)).all()


@router.post("/designations", response_model=DesignationOut, status_code=status.HTTP_201_CREATED)
def create_designation(
    payload: DesignationCreate,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    des = Designation(company_id=ctx.company_id, title=payload.title)
    db.add(des)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "DESIGNATION_EXISTS", "Designation already exists") from exc
    db.refresh(des)
    return des


@router.get("/holidays", response_model=list[HolidayOut])
def list_holidays(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return db.scalars(select(Holiday).where(Holiday.company_id == ctx.company_id).order_by(Holiday.holiday_date)).all()


@router.post("/holidays", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
def create_holiday(
    payload: HolidayCreate,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    hol = Holiday(company_id=ctx.company_id, **payload.model_dump())
    db.add(hol)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "HOLIDAY_EXISTS", "Holiday already exists on that date") from exc
    db.refresh(hol)
    return hol


@router.get("/announcements", response_model=list[AnnouncementOut])
def list_announcements(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    stmt = select(Announcement).where(Announcement.company_id == ctx.company_id)
    if ctx.user.department_id:
        stmt = stmt.where(
            or_(
                Announcement.target_scope == AnnouncementScope.COMPANY,
                Announcement.target_department_id == ctx.user.department_id,
            )
        )
    else:
        stmt = stmt.where(Announcement.target_scope == AnnouncementScope.COMPANY)
    return db.scalars(stmt.order_by(Announcement.published_at.desc())).all()


@router.post("/announcements", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED)
def create_announcement(
    payload: AnnouncementCreate,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR, UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    _validate_tenant_fk(db, Department, payload.target_department_id, ctx.company_id, "Department")
    ann = Announcement(
        company_id=ctx.company_id,
        title=payload.title,
        body=payload.body,
        target_scope=payload.target_scope,
        target_department_id=payload.target_department_id,
        published_by=ctx.user.id,
    )
    db.add(ann)
    target_users = select(User.id).where(User.company_id == ctx.company_id, User.is_active.is_(True))
    if payload.target_scope == AnnouncementScope.DEPARTMENT and payload.target_department_id:
        target_users = target_users.where(User.department_id == payload.target_department_id)
    for uid in db.scalars(target_users).all():
        db.add(
            Notification(
                company_id=ctx.company_id,
                user_id=uid,
                category=NotificationCategory.ANNOUNCEMENT,
                title=payload.title,
                body=payload.body,
            )
        )
    db.commit()
    db.refresh(ann)
    return ann


@router.get("/notifications", response_model=PaginatedResponse)
def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    unread_only: bool = False,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    stmt = select(Notification).where(Notification.company_id == ctx.company_id, Notification.user_id == ctx.user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return build_paginated([NotificationOut.model_validate(r) for r in rows], total, page, page_size)


@router.patch("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.company_id == ctx.company_id,
            Notification.user_id == ctx.user.id,
        )
    )
    if notif is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOTIFICATION_NOT_FOUND", "Notification not found")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return notif


@router.get("/audit-logs", response_model=PaginatedResponse)
def list_company_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN)),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog).where(AuditLog.company_id == ctx.company_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return build_paginated([AuditLogOut.model_validate(r) for r in rows], total, page, page_size)
