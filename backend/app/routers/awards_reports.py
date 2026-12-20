"""Tenant-scoped Awards Configuration, Idempotent Award Grants, and Exportable CSV/JSON Reports."""

import csv
from datetime import date
import io
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AttendanceRecord,
    AwardGrant,
    AwardGrantMode,
    AwardRule,
    AwardTier,
    EmployeePointsLedger,
    GoalScope,
    LeaveRequest,
    User,
    UserRole,
    WellnessEntry,
)
from app.schemas import (
    AwardGrantOut,
    AwardRuleCreate,
    AwardRuleOut,
    AwardRuleUpdate,
    AwardTierCreate,
    AwardTierOut,
    ManualAwardGrantRequest,
    PaginatedResponse,
    build_paginated,
)
from app.security import AppError, TenantContext, get_tenant_context, record_audit_log, require_roles
from app.services.award_engine import (
    check_rule_eligibility,
    evaluate_company_rules,
    grant_award_idempotent,
)

router = APIRouter(tags=["Awards & Reports"])


# --- Award Tiers & Rules ---
@router.get("/awards/tiers", response_model=list[AwardTierOut])
def list_award_tiers(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return db.scalars(
        select(AwardTier)
        .where(AwardTier.company_id == ctx.company_id, AwardTier.is_global_template.is_(False))
        .order_by(AwardTier.rank_order.asc())
    ).all()


@router.post("/awards/tiers", response_model=AwardTierOut, status_code=status.HTTP_201_CREATED)
def create_award_tier(
    payload: AwardTierCreate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    tier = AwardTier(
        company_id=ctx.company_id,
        is_global_template=False,
        code=payload.code.upper(),
        name=payload.name,
        rank_order=payload.rank_order,
        min_points_required=payload.min_points_required,
        badge_color=payload.badge_color,
        icon_key=payload.icon_key,
    )
    db.add(tier)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(status.HTTP_409_CONFLICT, "AWARD_TIER_EXISTS", "Award tier code already exists in your company") from exc

    record_audit_log(
        db,
        actor=ctx.user,
        action="AWARD_TIER_CREATED",
        entity_type="AwardTier",
        entity_id=tier.id,
        company_id=ctx.company_id,
        details={"code": tier.code, "name": tier.name},
        request=request,
    )
    db.commit()
    db.refresh(tier)
    return tier


@router.get("/awards/rules", response_model=list[AwardRuleOut])
def list_award_rules(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return db.scalars(
        select(AwardRule).where(AwardRule.company_id == ctx.company_id, AwardRule.is_global_template.is_(False))
    ).all()


@router.post("/awards/rules", response_model=AwardRuleOut, status_code=status.HTTP_201_CREATED)
def create_award_rule(
    payload: AwardRuleCreate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    tier = db.scalar(select(AwardTier).where(AwardTier.id == payload.tier_id, AwardTier.company_id == ctx.company_id))
    if tier is None:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_TENANT_REFERENCE", "Award tier not found in your company")

    rule = AwardRule(
        company_id=ctx.company_id,
        is_global_template=False,
        tier_id=tier.id,
        name=payload.name,
        description=payload.description,
        trigger_source=payload.trigger_source,
        evaluation_period=payload.evaluation_period,
        target_scope=payload.target_scope,
        threshold_config=payload.threshold_config,
        points_value=payload.points_value,
        reward_benefit_text=payload.reward_benefit_text,
        auto_grant=payload.auto_grant,
    )
    db.add(rule)
    db.flush()
    record_audit_log(
        db,
        actor=ctx.user,
        action="AWARD_RULE_CREATED",
        entity_type="AwardRule",
        entity_id=rule.id,
        company_id=ctx.company_id,
        details={"name": rule.name, "trigger": rule.trigger_source.value},
        request=request,
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.patch("/awards/rules/{rule_id}", response_model=AwardRuleOut)
def update_award_rule(
    rule_id: uuid.UUID,
    payload: AwardRuleUpdate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    rule = db.scalar(select(AwardRule).where(AwardRule.id == rule_id, AwardRule.company_id == ctx.company_id))
    if rule is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "AWARD_RULE_NOT_FOUND", "Award rule not found")
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(rule, k, v)
    record_audit_log(
        db,
        actor=ctx.user,
        action="AWARD_RULE_UPDATED",
        entity_type="AwardRule",
        entity_id=rule.id,
        company_id=ctx.company_id,
        details={k: str(v) for k, v in updates.items()},
        request=request,
    )
    db.commit()
    db.refresh(rule)
    return rule


# --- Eligible Preview, Automatic Evaluation & Grants ---
@router.get("/awards/eligible")
def list_eligible_employees(
    ref_date: date | None = None,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    eval_date = ref_date or date.today()
    rules = db.scalars(
        select(AwardRule).where(
            AwardRule.company_id == ctx.company_id,
            AwardRule.is_global_template.is_(False),
            AwardRule.is_active.is_(True),
        )
    ).all()
    employees = db.scalars(select(User).where(User.company_id == ctx.company_id, User.is_active.is_(True))).all()

    eligible = []
    for rule in rules:
        for emp in employees:
            ok, period_key = check_rule_eligibility(db, ctx.company_id, emp, rule, eval_date)
            if ok:
                already_granted = (
                    db.scalar(
                        select(AwardGrant.id).where(
                            AwardGrant.company_id == ctx.company_id,
                            AwardGrant.employee_id == emp.id,
                            AwardGrant.rule_id == rule.id,
                            AwardGrant.evaluation_period_key == period_key,
                        )
                    )
                    is not None
                )
                eligible.append(
                    {
                        "rule_id": str(rule.id),
                        "rule_name": rule.name,
                        "employee_id": str(emp.id),
                        "full_name": emp.full_name,
                        "evaluation_period_key": period_key,
                        "already_granted": already_granted,
                    }
                )
    return {"date": eval_date.isoformat(), "eligible": eligible}


@router.post("/awards/evaluate")
def trigger_award_evaluation(
    request: Request,
    ref_date: date | None = None,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    eval_date = ref_date or date.today()
    granted = evaluate_company_rules(db, ctx.company_id, eval_date)
    record_audit_log(
        db,
        actor=ctx.user,
        action="AWARDS_EVALUATED",
        entity_type="Company",
        entity_id=ctx.company_id,
        company_id=ctx.company_id,
        details={"date": eval_date.isoformat(), "newly_granted_count": len(granted)},
        request=request,
    )
    db.commit()
    return {"date": eval_date.isoformat(), "newly_granted_count": len(granted), "granted_ids": [str(g.id) for g in granted]}


@router.get("/awards/grants")
def list_award_grants(
    employee_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    target_emp_id = ctx.user.id if ctx.role == UserRole.EMPLOYEE else employee_id
    stmt = select(AwardGrant).where(AwardGrant.company_id == ctx.company_id)
    if target_emp_id:
        stmt = stmt.where(AwardGrant.employee_id == target_emp_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    grants = db.scalars(
        stmt.order_by(AwardGrant.granted_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    # Calculate personal points & next-tier progress
    my_points = (
        db.scalar(
            select(func.coalesce(func.sum(EmployeePointsLedger.points), 0)).where(
                EmployeePointsLedger.company_id == ctx.company_id,
                EmployeePointsLedger.employee_id == ctx.user.id,
            )
        )
        or 0
    )
    tiers = db.scalars(
        select(AwardTier)
        .where(AwardTier.company_id == ctx.company_id, AwardTier.is_global_template.is_(False))
        .order_by(AwardTier.min_points_required.asc())
    ).all()
    current_tier = None
    next_tier = None
    for t in tiers:
        if int(my_points) >= t.min_points_required:
            current_tier = t
        elif next_tier is None:
            next_tier = t

    return {
        "my_points": int(my_points),
        "current_tier": AwardTierOut.model_validate(current_tier) if current_tier else None,
        "next_tier": AwardTierOut.model_validate(next_tier) if next_tier else None,
        "grants": build_paginated([AwardGrantOut.model_validate(g) for g in grants], total, page, page_size),
    }


@router.post("/awards/grants", status_code=status.HTTP_201_CREATED)
def manual_award_grant(
    payload: ManualAwardGrantRequest,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    tier = db.scalar(select(AwardTier).where(AwardTier.id == payload.tier_id, AwardTier.company_id == ctx.company_id))
    if tier is None:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_TENANT_REFERENCE", "Award tier not found in your company")

    if payload.target_scope == GoalScope.INDIVIDUAL:
        if payload.employee_id is None:
            raise AppError(status.HTTP_400_BAD_REQUEST, "EMPLOYEE_REQUIRED", "employee_id is required")
        targets = db.scalars(select(User).where(User.id == payload.employee_id, User.company_id == ctx.company_id)).all()
    elif payload.target_scope == GoalScope.DEPARTMENT:
        if payload.department_id is None:
            raise AppError(status.HTTP_400_BAD_REQUEST, "DEPARTMENT_REQUIRED", "department_id is required")
        targets = db.scalars(
            select(User).where(User.department_id == payload.department_id, User.company_id == ctx.company_id, User.is_active.is_(True))
        ).all()
    else:
        targets = db.scalars(select(User).where(User.company_id == ctx.company_id, User.is_active.is_(True))).all()

    if not targets:
        raise AppError(status.HTTP_404_NOT_FOUND, "NO_TARGETS_FOUND", "No matching active employees found in your company")

    period_key = f"manual:{uuid.uuid4()}"
    created = []
    for emp in targets:
        g = grant_award_idempotent(
            db,
            company_id=ctx.company_id,
            employee_id=emp.id,
            tier_id=tier.id,
            rule_id=None,
            evaluation_period_key=period_key,
            grant_mode=AwardGrantMode.MANUAL,
            points_awarded=payload.points_awarded,
            reward_benefit_snapshot=payload.reward_benefit_snapshot,
            reason=payload.reason,
            granted_by=ctx.user.id,
        )
        if g:
            created.append(g)

    record_audit_log(
        db,
        actor=ctx.user,
        action="MANUAL_AWARD_GRANTED",
        entity_type="AwardGrant",
        entity_id=created[0].id if created else tier.id,
        company_id=ctx.company_id,
        details={"scope": payload.target_scope.value, "count": len(created), "tier": tier.code},
        request=request,
    )
    db.commit()
    return {"granted_count": len(created), "grants": [AwardGrantOut.model_validate(g) for g in created]}


# --- Exportable Reports (Attendance, Leave, Wellness, Awards) ---
@router.get("/reports/{report_type}")
def generate_report(
    report_type: str,
    export_format: str = Query("json", alias="format", pattern="^(json|csv)$"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    rt = report_type.lower()
    if rt not in {"attendance", "leave", "wellness", "awards"}:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_REPORT_TYPE", "Supported reports: attendance, leave, wellness, awards")

    rows: list[dict] = []
    if rt == "attendance":
        stmt = select(AttendanceRecord, User.full_name).join(User, User.id == AttendanceRecord.employee_id).where(
            AttendanceRecord.company_id == ctx.company_id
        )
        if ctx.role == UserRole.EMPLOYEE:
            stmt = stmt.where(AttendanceRecord.employee_id == ctx.user.id)
        elif ctx.role == UserRole.MANAGER:
            stmt = stmt.where((User.manager_id == ctx.user.id) | (User.id == ctx.user.id))
        for rec, name in db.execute(stmt.order_by(AttendanceRecord.attendance_date.desc())).all():
            rows.append(
                {
                    "employee": name,
                    "date": rec.attendance_date.isoformat(),
                    "status": rec.status.value,
                    "working_minutes": rec.working_minutes or 0,
                }
            )
    elif rt == "leave":
        stmt = select(LeaveRequest, User.full_name).join(User, User.id == LeaveRequest.employee_id).where(
            LeaveRequest.company_id == ctx.company_id
        )
        if ctx.role == UserRole.EMPLOYEE:
            stmt = stmt.where(LeaveRequest.employee_id == ctx.user.id)
        elif ctx.role == UserRole.MANAGER:
            stmt = stmt.where((User.manager_id == ctx.user.id) | (User.id == ctx.user.id))
        for lr, name in db.execute(stmt.order_by(LeaveRequest.created_at.desc())).all():
            rows.append(
                {
                    "employee": name,
                    "start_date": lr.start_date.isoformat(),
                    "end_date": lr.end_date.isoformat(),
                    "days": str(lr.days_count),
                    "status": lr.status.value,
                }
            )
    elif rt == "wellness":
        stmt = select(WellnessEntry, User.full_name).join(User, User.id == WellnessEntry.employee_id).where(
            WellnessEntry.company_id == ctx.company_id
        )
        if ctx.role == UserRole.EMPLOYEE:
            stmt = stmt.where(WellnessEntry.employee_id == ctx.user.id)
        elif ctx.role == UserRole.MANAGER:
            stmt = stmt.where((User.manager_id == ctx.user.id) | (User.id == ctx.user.id))
        for ent, name in db.execute(stmt.order_by(WellnessEntry.entry_date.desc())).all():
            rows.append(
                {
                    "employee": name,
                    "date": ent.entry_date.isoformat(),
                    "metric": ent.metric_type.value,
                    "value": str(ent.value),
                    "unit": ent.unit,
                    "data_source": ent.data_source.value,
                }
            )
    else:
        stmt = (
            select(AwardGrant, User.full_name, AwardTier.name)
            .join(User, User.id == AwardGrant.employee_id)
            .join(AwardTier, AwardTier.id == AwardGrant.tier_id)
            .where(AwardGrant.company_id == ctx.company_id)
        )
        if ctx.role == UserRole.EMPLOYEE:
            stmt = stmt.where(AwardGrant.employee_id == ctx.user.id)
        elif ctx.role == UserRole.MANAGER:
            stmt = stmt.where((User.manager_id == ctx.user.id) | (User.id == ctx.user.id))
        for ag, name, tier_name in db.execute(stmt.order_by(AwardGrant.granted_at.desc())).all():
            rows.append(
                {
                    "employee": name,
                    "tier": tier_name,
                    "mode": ag.grant_mode.value,
                    "points": ag.points_awarded,
                    "reason": ag.reason or "",
                    "granted_at": ag.granted_at.isoformat(),
                }
            )

    if export_format == "csv":
        buf = io.StringIO()
        headers = list(rows[0].keys()) if rows else ["empty"]
        writer = csv.DictWriter(buf, fieldnames=headers)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={rt}_report.csv"},
        )
    return {"report_type": rt, "count": len(rows), "items": rows}
