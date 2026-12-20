"""Tenant-scoped Attendance, Leave Management, and Permission Request endpoints."""

from datetime import date, datetime, timezone
from decimal import Decimal
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AttendanceRecord,
    AttendanceStatus,
    Holiday,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
    Notification,
    NotificationCategory,
    PermissionRequest,
    RequestStatus,
    User,
    UserRole,
)
from app.schemas import (
    AttendanceOut,
    CheckInRequest,
    CheckOutRequest,
    LeaveBalanceOut,
    LeavePolicyCreate,
    LeavePolicyOut,
    LeaveRequestCreate,
    LeaveRequestOut,
    PaginatedResponse,
    PermissionRequestCreate,
    PermissionRequestOut,
    RequestDecisionBody,
    build_paginated,
)
from app.security import AppError, TenantContext, get_tenant_context, record_audit_log, require_roles

router = APIRouter(tags=["Attendance, Leave & Permissions"])


def _company_today(tz_name: str) -> date:
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = timezone.utc
    return datetime.now(tz).date()


def _notify_approvers(db: Session, ctx: TenantContext, category: NotificationCategory, title: str, body: str) -> None:
    approvers = select(User.id).where(
        User.company_id == ctx.company_id,
        User.is_active.is_(True),
        or_(User.id == ctx.user.manager_id, User.role.in_([UserRole.HR, UserRole.COMPANY_ADMIN])),
    )
    for uid in set(db.scalars(approvers).all()):
        if uid != ctx.user.id:
            db.add(Notification(company_id=ctx.company_id, user_id=uid, category=category, title=title, body=body))


# --- Attendance ---
@router.post("/attendance/check-in", response_model=AttendanceOut, status_code=status.HTTP_201_CREATED)
def check_in(
    payload: CheckInRequest | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    today = _company_today(ctx.company.timezone)
    record = AttendanceRecord(
        company_id=ctx.company_id,
        employee_id=ctx.user.id,
        attendance_date=today,
        check_in_at=now,
        status=AttendanceStatus.PRESENT,
        notes=payload.notes if payload else None,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_CHECK_IN",
            "Attendance check-in already exists for today",
        ) from exc
    db.refresh(record)
    return record


@router.post("/attendance/check-out", response_model=AttendanceOut)
def check_out(
    payload: CheckOutRequest | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    today = _company_today(ctx.company.timezone)
    record = db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.company_id == ctx.company_id,
            AttendanceRecord.employee_id == ctx.user.id,
            AttendanceRecord.attendance_date == today,
        )
    )
    if record is None:
        raise AppError(status.HTTP_400_BAD_REQUEST, "NO_ACTIVE_CHECK_IN", "Cannot check out before checking in today")
    if record.check_out_at is not None:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_CHECKED_OUT", "Already checked out for today")

    now = datetime.now(timezone.utc)
    record.check_out_at = now
    record.working_minutes = max(0, int((now - record.check_in_at).total_seconds() // 60))
    if payload and payload.notes:
        record.notes = payload.notes

    from app.services.award_engine import evaluate_employee_rules

    db.flush()
    evaluate_employee_rules(db, ctx.company_id, ctx.user, today)
    db.commit()
    db.refresh(record)
    return record


@router.get("/attendance", response_model=PaginatedResponse)
def list_attendance(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    date_from: date | None = None,
    date_to: date | None = None,
    employee_id: uuid.UUID | None = None,
    missing_for_date: date | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    if missing_for_date is not None:
        if ctx.role == UserRole.EMPLOYEE:
            raise AppError(status.HTTP_403_FORBIDDEN, "INSUFFICIENT_ROLE", "Missing attendance report requires Manager, HR, or Admin")
        is_holiday = db.scalar(
            select(Holiday.id).where(Holiday.company_id == ctx.company_id, Holiday.holiday_date == missing_for_date)
        )
        if is_holiday:
            return build_paginated([], 0, page, page_size)

        emp_stmt = select(User).where(User.company_id == ctx.company_id, User.is_active.is_(True))
        if ctx.role == UserRole.MANAGER:
            emp_stmt = emp_stmt.where(User.manager_id == ctx.user.id)
        checked_ids = select(AttendanceRecord.employee_id).where(
            AttendanceRecord.company_id == ctx.company_id, AttendanceRecord.attendance_date == missing_for_date
        )
        on_leave_ids = select(LeaveRequest.employee_id).where(
            LeaveRequest.company_id == ctx.company_id,
            LeaveRequest.status == RequestStatus.APPROVED,
            LeaveRequest.start_date <= missing_for_date,
            LeaveRequest.end_date >= missing_for_date,
        )
        missing_stmt = emp_stmt.where(~User.id.in_(checked_ids), ~User.id.in_(on_leave_ids))
        total = db.scalar(select(func.count()).select_from(missing_stmt.subquery())) or 0
        missing_users = db.scalars(missing_stmt.order_by(User.full_name).offset((page - 1) * page_size).limit(page_size)).all()
        items = [
            {"employee_id": str(u.id), "full_name": u.full_name, "email": u.email, "date": str(missing_for_date), "status": "MISSING"}
            for u in missing_users
        ]
        return build_paginated(items, total, page, page_size)

    stmt = select(AttendanceRecord).where(AttendanceRecord.company_id == ctx.company_id)
    if ctx.role == UserRole.EMPLOYEE:
        stmt = stmt.where(AttendanceRecord.employee_id == ctx.user.id)
    elif ctx.role == UserRole.MANAGER:
        sub_ids = select(User.id).where(User.company_id == ctx.company_id, User.manager_id == ctx.user.id)
        stmt = stmt.where(or_(AttendanceRecord.employee_id == ctx.user.id, AttendanceRecord.employee_id.in_(sub_ids)))

    if employee_id:
        stmt = stmt.where(AttendanceRecord.employee_id == employee_id)
    if date_from:
        stmt = stmt.where(AttendanceRecord.attendance_date >= date_from)
    if date_to:
        stmt = stmt.where(AttendanceRecord.attendance_date <= date_to)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(AttendanceRecord.attendance_date.desc(), AttendanceRecord.check_in_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return build_paginated([AttendanceOut.model_validate(r) for r in rows], total, page, page_size)


# --- Leave Policies, Balances & Requests ---
@router.get("/leaves/policies", response_model=list[LeavePolicyOut])
def list_leave_policies(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return db.scalars(select(LeaveType).where(LeaveType.company_id == ctx.company_id).order_by(LeaveType.name)).all()


@router.post("/leaves/policies", response_model=LeavePolicyOut, status_code=status.HTTP_201_CREATED)
def create_leave_policy(
    payload: LeavePolicyCreate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    lt = LeaveType(
        company_id=ctx.company_id,
        code=payload.code.upper(),
        name=payload.name,
        annual_quota_days=payload.annual_quota_days,
        requires_reason=payload.requires_reason,
    )
    db.add(lt)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "LEAVE_POLICY_EXISTS", "Leave policy code already exists") from exc

    year = date.today().year
    for emp_id in db.scalars(select(User.id).where(User.company_id == ctx.company_id, User.is_active.is_(True))).all():
        db.add(
            LeaveBalance(
                company_id=ctx.company_id,
                employee_id=emp_id,
                leave_type_id=lt.id,
                year=year,
                allocated_days=lt.annual_quota_days,
            )
        )
    record_audit_log(
        db,
        actor=ctx.user,
        action="LEAVE_POLICY_CREATED",
        entity_type="LeaveType",
        entity_id=lt.id,
        company_id=ctx.company_id,
        details={"code": lt.code, "quota": str(lt.annual_quota_days)},
        request=request,
    )
    db.commit()
    db.refresh(lt)
    return lt


@router.get("/leaves/balances", response_model=list[LeaveBalanceOut])
def list_leave_balances(
    employee_id: uuid.UUID | None = None,
    year: int | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    target_year = year or date.today().year
    target_emp_id = ctx.user.id if ctx.role == UserRole.EMPLOYEE or employee_id is None else employee_id
    if ctx.role == UserRole.MANAGER and target_emp_id != ctx.user.id:
        is_direct = db.scalar(
            select(User.id).where(User.id == target_emp_id, User.company_id == ctx.company_id, User.manager_id == ctx.user.id)
        )
        if not is_direct:
            raise AppError(status.HTTP_403_FORBIDDEN, "INSUFFICIENT_ROLE", "Cannot view non-direct-report balance")

    rows = db.execute(
        select(LeaveBalance, LeaveType)
        .join(LeaveType, LeaveType.id == LeaveBalance.leave_type_id)
        .where(
            LeaveBalance.company_id == ctx.company_id,
            LeaveBalance.employee_id == target_emp_id,
            LeaveBalance.year == target_year,
        )
    ).all()
    return [
        LeaveBalanceOut(
            id=bal.id,
            employee_id=bal.employee_id,
            leave_type_id=bal.leave_type_id,
            leave_type_code=lt.code,
            leave_type_name=lt.name,
            year=bal.year,
            allocated_days=bal.allocated_days,
            used_days=bal.used_days,
            remaining_days=bal.allocated_days - bal.used_days,
        )
        for bal, lt in rows
    ]


@router.get("/leaves/requests", response_model=PaginatedResponse)
def list_leave_requests(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    req_status: RequestStatus | None = Query(None, alias="status"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    stmt = select(LeaveRequest).where(LeaveRequest.company_id == ctx.company_id)
    if ctx.role == UserRole.EMPLOYEE:
        stmt = stmt.where(LeaveRequest.employee_id == ctx.user.id)
    elif ctx.role == UserRole.MANAGER:
        sub_ids = select(User.id).where(User.company_id == ctx.company_id, User.manager_id == ctx.user.id)
        stmt = stmt.where(or_(LeaveRequest.employee_id == ctx.user.id, LeaveRequest.employee_id.in_(sub_ids)))
    if req_status:
        stmt = stmt.where(LeaveRequest.status == req_status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(LeaveRequest.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return build_paginated([LeaveRequestOut.model_validate(r) for r in rows], total, page, page_size)


@router.post("/leaves/requests", response_model=LeaveRequestOut, status_code=status.HTTP_201_CREATED)
def apply_leave(
    payload: LeaveRequestCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    if payload.end_date < payload.start_date:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_DATE_RANGE", "End date must be on or after start date")

    lt = db.scalar(select(LeaveType).where(LeaveType.id == payload.leave_type_id, LeaveType.company_id == ctx.company_id))
    if lt is None or not lt.is_active:
        raise AppError(status.HTTP_404_NOT_FOUND, "LEAVE_TYPE_NOT_FOUND", "Leave type not found in your company")

    days_count = Decimal((payload.end_date - payload.start_date).days + 1)
    overlap = db.scalar(
        select(LeaveRequest.id).where(
            LeaveRequest.company_id == ctx.company_id,
            LeaveRequest.employee_id == ctx.user.id,
            LeaveRequest.status.in_([RequestStatus.PENDING, RequestStatus.APPROVED]),
            and_(LeaveRequest.start_date <= payload.end_date, LeaveRequest.end_date >= payload.start_date),
        )
    )
    if overlap:
        raise AppError(status.HTTP_409_CONFLICT, "OVERLAPPING_LEAVE", "Leave request overlaps an existing request")

    bal = db.scalar(
        select(LeaveBalance).where(
            LeaveBalance.company_id == ctx.company_id,
            LeaveBalance.employee_id == ctx.user.id,
            LeaveBalance.leave_type_id == lt.id,
            LeaveBalance.year == payload.start_date.year,
        )
    )
    if bal is None:
        bal = LeaveBalance(
            company_id=ctx.company_id,
            employee_id=ctx.user.id,
            leave_type_id=lt.id,
            year=payload.start_date.year,
            allocated_days=lt.annual_quota_days,
            used_days=Decimal("0.00"),
        )
        db.add(bal)
        db.flush()
    if (bal.allocated_days - bal.used_days) < days_count:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INSUFFICIENT_LEAVE_BALANCE", "Insufficient leave balance")

    lr = LeaveRequest(
        company_id=ctx.company_id,
        employee_id=ctx.user.id,
        leave_type_id=lt.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days_count=days_count,
        reason=payload.reason,
        status=RequestStatus.PENDING,
    )
    db.add(lr)
    _notify_approvers(
        db,
        ctx,
        NotificationCategory.LEAVE,
        f"Leave Request from {ctx.user.full_name}",
        f"{lt.name}: {payload.start_date} to {payload.end_date}",
    )
    db.commit()
    db.refresh(lr)
    return lr


@router.post("/leaves/requests/{request_id}/decision", response_model=LeaveRequestOut)
def decide_leave_request(
    request_id: uuid.UUID,
    payload: RequestDecisionBody,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR, UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    lr = db.scalar(select(LeaveRequest).where(LeaveRequest.id == request_id, LeaveRequest.company_id == ctx.company_id))
    if lr is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LEAVE_REQUEST_NOT_FOUND", "Leave request not found")
    if lr.employee_id == ctx.user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "SELF_APPROVAL_FORBIDDEN", "Users cannot approve or reject their own requests")
    if ctx.role == UserRole.MANAGER:
        emp = db.scalar(select(User).where(User.id == lr.employee_id, User.company_id == ctx.company_id))
        if emp is None or emp.manager_id != ctx.user.id:
            raise AppError(status.HTTP_403_FORBIDDEN, "NOT_DIRECT_REPORT", "Managers can only decide requests for direct reports")
    if lr.status != RequestStatus.PENDING:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_PROCESSED", f"Request is already {lr.status.value}")

    now = datetime.now(timezone.utc)
    if payload.action == "APPROVE":
        bal = db.scalar(
            select(LeaveBalance).where(
                LeaveBalance.company_id == ctx.company_id,
                LeaveBalance.employee_id == lr.employee_id,
                LeaveBalance.leave_type_id == lr.leave_type_id,
                LeaveBalance.year == lr.start_date.year,
            )
        )
        if bal is None or (bal.allocated_days - bal.used_days) < lr.days_count:
            raise AppError(status.HTTP_400_BAD_REQUEST, "INSUFFICIENT_LEAVE_BALANCE", "Employee balance is insufficient")
        bal.used_days += lr.days_count
        lr.status = RequestStatus.APPROVED
    else:
        lr.status = RequestStatus.REJECTED

    lr.reviewed_by = ctx.user.id
    lr.reviewed_at = now
    lr.review_note = payload.review_note

    db.add(
        Notification(
            company_id=ctx.company_id,
            user_id=lr.employee_id,
            category=NotificationCategory.LEAVE,
            title=f"Leave {lr.status.value.title()}",
            body=f"Your leave ({lr.start_date} to {lr.end_date}) was {lr.status.value.lower()}.",
        )
    )
    record_audit_log(
        db,
        actor=ctx.user,
        action=f"LEAVE_{lr.status.value}",
        entity_type="LeaveRequest",
        entity_id=lr.id,
        company_id=ctx.company_id,
        details={"employee_id": str(lr.employee_id), "days": str(lr.days_count)},
        request=request,
    )
    db.commit()
    db.refresh(lr)
    return lr


@router.post("/leaves/requests/{request_id}/cancel", response_model=LeaveRequestOut)
def cancel_leave_request(
    request_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    lr = db.scalar(
        select(LeaveRequest).where(
            LeaveRequest.id == request_id,
            LeaveRequest.company_id == ctx.company_id,
            LeaveRequest.employee_id == ctx.user.id,
        )
    )
    if lr is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "LEAVE_REQUEST_NOT_FOUND", "Leave request not found")

    today = _company_today(ctx.company.timezone)
    if lr.status == RequestStatus.APPROVED:
        if lr.start_date <= today:
            raise AppError(status.HTTP_400_BAD_REQUEST, "LEAVE_ALREADY_STARTED", "Cannot cancel approved leave that has already started")
        bal = db.scalar(
            select(LeaveBalance).where(
                LeaveBalance.company_id == ctx.company_id,
                LeaveBalance.employee_id == lr.employee_id,
                LeaveBalance.leave_type_id == lr.leave_type_id,
                LeaveBalance.year == lr.start_date.year,
            )
        )
        if bal:
            bal.used_days = max(Decimal("0.00"), bal.used_days - lr.days_count)
    elif lr.status != RequestStatus.PENDING:
        raise AppError(status.HTTP_409_CONFLICT, "CANNOT_CANCEL", f"Cannot cancel request in {lr.status.value} status")

    lr.status = RequestStatus.CANCELLED
    db.commit()
    db.refresh(lr)
    return lr


# --- Permission Requests ---
@router.get("/permissions/requests", response_model=PaginatedResponse)
def list_permission_requests(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    req_status: RequestStatus | None = Query(None, alias="status"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    stmt = select(PermissionRequest).where(PermissionRequest.company_id == ctx.company_id)
    if ctx.role == UserRole.EMPLOYEE:
        stmt = stmt.where(PermissionRequest.employee_id == ctx.user.id)
    elif ctx.role == UserRole.MANAGER:
        sub_ids = select(User.id).where(User.company_id == ctx.company_id, User.manager_id == ctx.user.id)
        stmt = stmt.where(or_(PermissionRequest.employee_id == ctx.user.id, PermissionRequest.employee_id.in_(sub_ids)))
    if req_status:
        stmt = stmt.where(PermissionRequest.status == req_status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(PermissionRequest.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return build_paginated([PermissionRequestOut.model_validate(r) for r in rows], total, page, page_size)


@router.post("/permissions/requests", response_model=PermissionRequestOut, status_code=status.HTTP_201_CREATED)
def apply_permission_request(
    payload: PermissionRequestCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    start_dt = datetime.combine(payload.request_date, payload.start_time)
    end_dt = datetime.combine(payload.request_date, payload.end_time)
    duration_minutes = int((end_dt - start_dt).total_seconds() // 60)
    if duration_minutes <= 0:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_TIME_RANGE", "End time must be after start time")

    pr = PermissionRequest(
        company_id=ctx.company_id,
        employee_id=ctx.user.id,
        request_type=payload.request_type,
        request_date=payload.request_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        duration_minutes=duration_minutes,
        reason=payload.reason,
        status=RequestStatus.PENDING,
    )
    db.add(pr)
    _notify_approvers(
        db,
        ctx,
        NotificationCategory.PERMISSION,
        f"Permission Request from {ctx.user.full_name}",
        f"{payload.request_type.value}: {payload.request_date} ({duration_minutes} mins)",
    )
    db.commit()
    db.refresh(pr)
    return pr


@router.post("/permissions/requests/{request_id}/decision", response_model=PermissionRequestOut)
def decide_permission_request(
    request_id: uuid.UUID,
    payload: RequestDecisionBody,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR, UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    pr = db.scalar(select(PermissionRequest).where(PermissionRequest.id == request_id, PermissionRequest.company_id == ctx.company_id))
    if pr is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PERMISSION_NOT_FOUND", "Permission request not found")
    if pr.employee_id == ctx.user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "SELF_APPROVAL_FORBIDDEN", "Users cannot approve or reject their own requests")
    if ctx.role == UserRole.MANAGER:
        emp = db.scalar(select(User).where(User.id == pr.employee_id, User.company_id == ctx.company_id))
        if emp is None or emp.manager_id != ctx.user.id:
            raise AppError(status.HTTP_403_FORBIDDEN, "NOT_DIRECT_REPORT", "Managers can only decide requests for direct reports")
    if pr.status != RequestStatus.PENDING:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_PROCESSED", f"Request is already {pr.status.value}")

    pr.status = RequestStatus.APPROVED if payload.action == "APPROVE" else RequestStatus.REJECTED
    pr.reviewed_by = ctx.user.id
    pr.reviewed_at = datetime.now(timezone.utc)
    pr.review_note = payload.review_note

    db.add(
        Notification(
            company_id=ctx.company_id,
            user_id=pr.employee_id,
            category=NotificationCategory.PERMISSION,
            title=f"Permission {pr.status.value.title()}",
            body=f"Your {pr.request_type.value.lower()} request on {pr.request_date} was {pr.status.value.lower()}.",
        )
    )
    record_audit_log(
        db,
        actor=ctx.user,
        action=f"PERMISSION_{pr.status.value}",
        entity_type="PermissionRequest",
        entity_id=pr.id,
        company_id=ctx.company_id,
        details={"employee_id": str(pr.employee_id), "request_type": pr.request_type.value},
        request=request,
    )
    db.commit()
    db.refresh(pr)
    return pr
