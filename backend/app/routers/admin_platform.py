"""Isolated Super Admin platform routes (/api/v1/platform/*). Strictly rejects tenant accounts."""

from decimal import Decimal
import secrets
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AuditLog,
    AwardRule,
    AwardTier,
    Company,
    CompanyStatus,
    LeaveBalance,
    LeaveType,
    SubscriptionPlan,
    User,
    UserRole,
    WellnessGoal,
)
from app.schemas import (
    AuditLogOut,
    AwardRuleCreate,
    AwardRuleOut,
    AwardTierOut,
    CompanyOnboardRequest,
    CompanyOut,
    CompanyUpdateRequest,
    PaginatedResponse,
    PlanCreate,
    PlanOut,
    PlanUpdate,
    WellnessGoalCreate,
    WellnessGoalOut,
    build_paginated,
)
from app.security import AppError, hash_password, record_audit_log, require_super_admin

router = APIRouter(
    prefix="/platform",
    tags=["Platform Super Admin"],
    dependencies=[Depends(require_super_admin)],
)


def _company_with_count(db: Session, company: Company) -> CompanyOut:
    emp_count = db.scalar(
        select(func.count(User.id)).where(User.company_id == company.id, User.role != UserRole.SUPER_ADMIN)
    ) or 0
    out = CompanyOut.model_validate(company)
    out.employee_count = emp_count
    return out


@router.get("/dashboard")
def platform_dashboard(db: Session = Depends(get_db)):
    total_companies = db.scalar(select(func.count(Company.id))) or 0
    active_companies = db.scalar(select(func.count(Company.id)).where(Company.status == CompanyStatus.ACTIVE)) or 0
    suspended_companies = db.scalar(select(func.count(Company.id)).where(Company.status == CompanyStatus.SUSPENDED)) or 0
    deactivated_companies = db.scalar(select(func.count(Company.id)).where(Company.status == CompanyStatus.DEACTIVATED)) or 0
    total_employees = db.scalar(select(func.count(User.id)).where(User.role != UserRole.SUPER_ADMIN)) or 0

    plan_rows = db.execute(
        select(SubscriptionPlan.name, func.count(Company.id))
        .outerjoin(Company, Company.plan_id == SubscriptionPlan.id)
        .group_by(SubscriptionPlan.id, SubscriptionPlan.name)
    ).all()

    return {
        "total_companies": total_companies,
        "active_companies": active_companies,
        "suspended_companies": suspended_companies,
        "deactivated_companies": deactivated_companies,
        "total_employees": total_employees,
        "plans_breakdown": [{"plan": name, "companies": count} for name, count in plan_rows],
    }


@router.get("/companies", response_model=PaginatedResponse)
def list_companies(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    company_status: CompanyStatus | None = Query(None, alias="status"),
    plan_id: uuid.UUID | None = None,
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    stmt = select(Company)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Company.name.ilike(pattern), Company.slug.ilike(pattern)))
    if company_status:
        stmt = stmt.where(Company.status == company_status)
    if plan_id:
        stmt = stmt.where(Company.plan_id == plan_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order_col = Company.onboarded_at.asc() if sort_dir == "asc" else Company.onboarded_at.desc()
    companies = db.scalars(stmt.order_by(order_col).offset((page - 1) * page_size).limit(page_size)).all()
    return build_paginated([_company_with_count(db, c) for c in companies], total, page, page_size)


@router.post("/companies", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
def onboard_company(
    payload: CompanyOnboardRequest,
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    plan = db.get(SubscriptionPlan, payload.plan_id)
    if plan is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", "Subscription plan not found")
    if db.scalar(select(Company.id).where(Company.slug == payload.slug)):
        raise AppError(status.HTTP_409_CONFLICT, "COMPANY_SLUG_EXISTS", "Company slug already exists")
    if db.scalar(select(User.id).where(User.email == payload.admin_email.lower())):
        raise AppError(status.HTTP_409_CONFLICT, "EMAIL_EXISTS", "Admin email is already registered")

    company = Company(
        name=payload.name,
        slug=payload.slug,
        plan_id=plan.id,
        status=CompanyStatus.ACTIVE,
        timezone=payload.timezone,
        feature_flags=payload.feature_flags if payload.feature_flags is not None else dict(plan.default_features),
        onboarding_token=secrets.token_urlsafe(24),
    )
    db.add(company)
    db.flush()

    initial_admin = User(
        company_id=company.id,
        email=payload.admin_email.lower(),
        password_hash=hash_password(payload.admin_password),
        full_name=payload.admin_full_name,
        role=UserRole.COMPANY_ADMIN,
        employee_code="ADM-001",
    )
    db.add(initial_admin)
    db.flush()

    leave_defaults = payload.default_leave_types or [
        {"code": "ANNUAL", "name": "Annual Leave", "annual_quota_days": "15.00"},
        {"code": "SICK", "name": "Sick Leave", "annual_quota_days": "10.00"},
        {"code": "CASUAL", "name": "Casual Leave", "annual_quota_days": "5.00"},
    ]
    current_year = company.onboarded_at.year
    for lt_data in leave_defaults:
        lt = LeaveType(
            company_id=company.id,
            code=lt_data["code"],
            name=lt_data["name"],
            annual_quota_days=Decimal(str(lt_data["annual_quota_days"])),
        )
        db.add(lt)
        db.flush()
        db.add(
            LeaveBalance(
                company_id=company.id,
                employee_id=initial_admin.id,
                leave_type_id=lt.id,
                year=current_year,
                allocated_days=lt.annual_quota_days,
                used_days=Decimal("0.00"),
            )
        )

    record_audit_log(
        db,
        actor=admin_user,
        action="COMPANY_ONBOARDED",
        entity_type="Company",
        entity_id=company.id,
        company_id=company.id,
        details={"slug": company.slug, "admin_email": initial_admin.email},
        request=request,
    )
    db.commit()
    db.refresh(company)
    return _company_with_count(db, company)


@router.get("/companies/{company_id}", response_model=CompanyOut)
def get_company(company_id: uuid.UUID, db: Session = Depends(get_db)):
    company = db.get(Company, company_id)
    if company is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "COMPANY_NOT_FOUND", "Company not found")
    return _company_with_count(db, company)


@router.patch("/companies/{company_id}", response_model=CompanyOut)
def update_company(
    company_id: uuid.UUID,
    payload: CompanyUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    company = db.get(Company, company_id)
    if company is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "COMPANY_NOT_FOUND", "Company not found")

    changes = {}
    if payload.plan_id is not None:
        if db.get(SubscriptionPlan, payload.plan_id) is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", "Plan not found")
        company.plan_id = payload.plan_id
        changes["plan_id"] = str(payload.plan_id)
    if payload.status is not None:
        changes["status"] = f"{company.status.value}->{payload.status.value}"
        company.status = payload.status
    if payload.support_status is not None:
        company.support_status = payload.support_status
        changes["support_status"] = payload.support_status.value
    if payload.feature_flags is not None:
        company.feature_flags = payload.feature_flags
        changes["feature_flags"] = payload.feature_flags
    if payload.timezone is not None:
        company.timezone = payload.timezone
        changes["timezone"] = payload.timezone

    record_audit_log(
        db,
        actor=admin_user,
        action="COMPANY_UPDATED",
        entity_type="Company",
        entity_id=company.id,
        company_id=company.id,
        details=changes,
        request=request,
    )
    db.commit()
    db.refresh(company)
    return _company_with_count(db, company)


@router.get("/plans", response_model=list[PlanOut])
def list_plans(db: Session = Depends(get_db)):
    return db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.max_employees.asc())).all()


@router.post("/plans", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: PlanCreate,
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    if db.scalar(select(SubscriptionPlan.id).where(SubscriptionPlan.code == payload.code)):
        raise AppError(status.HTTP_409_CONFLICT, "PLAN_CODE_EXISTS", "Subscription plan code already exists")
    plan = SubscriptionPlan(**payload.model_dump())
    db.add(plan)
    db.flush()
    record_audit_log(
        db,
        actor=admin_user,
        action="PLAN_CREATED",
        entity_type="SubscriptionPlan",
        entity_id=plan.id,
        details={"code": plan.code},
        request=request,
    )
    db.commit()
    db.refresh(plan)
    return plan


@router.patch("/plans/{plan_id}", response_model=PlanOut)
def update_plan(
    plan_id: uuid.UUID,
    payload: PlanUpdate,
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    plan = db.get(SubscriptionPlan, plan_id)
    if plan is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", "Subscription plan not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(plan, k, v)
    record_audit_log(
        db,
        actor=admin_user,
        action="PLAN_UPDATED",
        entity_type="SubscriptionPlan",
        entity_id=plan.id,
        details=payload.model_dump(exclude_unset=True),
        request=request,
    )
    db.commit()
    db.refresh(plan)
    return plan


@router.get("/templates/wellness", response_model=list[WellnessGoalOut])
def list_global_wellness_templates(db: Session = Depends(get_db)):
    return db.scalars(select(WellnessGoal).where(WellnessGoal.is_global_template.is_(True))).all()


@router.post("/templates/wellness", response_model=WellnessGoalOut, status_code=status.HTTP_201_CREATED)
def create_global_wellness_template(
    payload: WellnessGoalCreate,
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    from datetime import date as _date

    tmpl = WellnessGoal(
        company_id=None,
        is_global_template=True,
        scope=payload.scope,
        metric_type=payload.metric_type,
        title=payload.title,
        target_value=payload.target_value,
        unit=payload.unit,
        period=payload.period,
        window_start=payload.window_start,
        window_end=payload.window_end,
        effective_from=payload.effective_from or _date.today(),
    )
    db.add(tmpl)
    db.flush()
    record_audit_log(
        db,
        actor=admin_user,
        action="GLOBAL_WELLNESS_TEMPLATE_CREATED",
        entity_type="WellnessGoal",
        entity_id=tmpl.id,
        details={"metric": tmpl.metric_type.value},
        request=request,
    )
    db.commit()
    db.refresh(tmpl)
    return tmpl


@router.get("/templates/awards")
def list_global_award_templates(db: Session = Depends(get_db)):
    tiers = db.scalars(select(AwardTier).where(AwardTier.is_global_template.is_(True)).order_by(AwardTier.rank_order)).all()
    rules = db.scalars(select(AwardRule).where(AwardRule.is_global_template.is_(True))).all()
    return {
        "tiers": [AwardTierOut.model_validate(t) for t in tiers],
        "rules": [AwardRuleOut.model_validate(r) for r in rules],
    }


@router.post("/templates/awards", response_model=AwardRuleOut, status_code=status.HTTP_201_CREATED)
def create_global_award_template(
    payload: AwardRuleCreate,
    request: Request,
    admin_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    tier = db.scalar(select(AwardTier).where(AwardTier.id == payload.tier_id, AwardTier.is_global_template.is_(True)))
    if tier is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "TEMPLATE_TIER_NOT_FOUND", "Global template tier not found")
    rule = AwardRule(
        company_id=None,
        is_global_template=True,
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
        actor=admin_user,
        action="GLOBAL_AWARD_TEMPLATE_CREATED",
        entity_type="AwardRule",
        entity_id=rule.id,
        details={"name": rule.name},
        request=request,
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.get("/audit-logs", response_model=PaginatedResponse)
def platform_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    company_id: uuid.UUID | None = None,
    action: str | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog)
    if company_id:
        stmt = stmt.where(AuditLog.company_id == company_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return build_paginated([AuditLogOut.model_validate(r) for r in rows], total, page, page_size)
