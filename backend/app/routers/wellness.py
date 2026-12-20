"""Tenant-scoped Wellness Goals, Auto/Manual Entries, Historical Reports, Challenges & Proofs."""

from datetime import date, datetime, timezone
from decimal import Decimal
import json
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    ChallengeCompletion,
    ChallengeParticipation,
    ChallengeProofType,
    ChallengeStatus,
    ChallengeTask,
    Department,
    EmployeePointsLedger,
    GoalPeriod,
    GoalScope,
    Notification,
    NotificationCategory,
    User,
    UserRole,
    WellnessChallenge,
    WellnessDataSource,
    WellnessEntry,
    WellnessGoal,
    WellnessMetricType,
)
from app.schemas import (
    ChallengeCreate,
    ChallengeOut,
    ChallengeTaskCreate,
    PaginatedResponse,
    WellnessEntryCreate,
    WellnessEntryOut,
    WellnessGoalCreate,
    WellnessGoalOut,
    WellnessGoalUpdate,
    build_paginated,
)
from app.security import AppError, TenantContext, get_tenant_context, record_audit_log, require_roles
from app.services.award_engine import evaluate_employee_rules
from app.services.wellness_calc import (
    compute_wellness_summary,
    evaluate_challenge_task_submission,
    read_proof_file,
    recalculate_participation_metrics,
    resolve_effective_goals,
    save_proof_upload,
)

router = APIRouter(tags=["Wellness & Challenges"])


# --- Dynamic Wellness Goals ---
@router.get("/wellness/goals")
def list_wellness_goals(
    target_date: date | None = None,
    include_all_company: bool = False,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ref_date = target_date or date.today()
    if include_all_company and ctx.role in (UserRole.COMPANY_ADMIN, UserRole.HR):
        goals = db.scalars(
            select(WellnessGoal)
            .where(WellnessGoal.company_id == ctx.company_id, WellnessGoal.is_global_template.is_(False))
            .order_by(WellnessGoal.scope, WellnessGoal.metric_type)
        ).all()
        return {"mode": "all", "goals": [WellnessGoalOut.model_validate(g) for g in goals]}

    resolved = resolve_effective_goals(db, ctx.company_id, ctx.user, ref_date)
    return {"mode": "resolved", "date": ref_date.isoformat(), "goals": [WellnessGoalOut.model_validate(g) for g in resolved]}


@router.post("/wellness/goals", response_model=WellnessGoalOut, status_code=status.HTTP_201_CREATED)
def create_wellness_goal(
    payload: WellnessGoalCreate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    if payload.scope == GoalScope.DEPARTMENT:
        if payload.target_department_id is None:
            raise AppError(status.HTTP_400_BAD_REQUEST, "DEPARTMENT_REQUIRED", "target_department_id required for DEPARTMENT scope")
        if db.scalar(select(Department.id).where(Department.id == payload.target_department_id, Department.company_id == ctx.company_id)) is None:
            raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_TENANT_REFERENCE", "Department not found in your company")
    if payload.scope == GoalScope.INDIVIDUAL:
        if payload.target_employee_id is None:
            raise AppError(status.HTTP_400_BAD_REQUEST, "EMPLOYEE_REQUIRED", "target_employee_id required for INDIVIDUAL scope")
        if db.scalar(select(User.id).where(User.id == payload.target_employee_id, User.company_id == ctx.company_id)) is None:
            raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_TENANT_REFERENCE", "Employee not found in your company")

    goal = WellnessGoal(
        company_id=ctx.company_id,
        is_global_template=False,
        scope=payload.scope,
        target_department_id=payload.target_department_id if payload.scope == GoalScope.DEPARTMENT else None,
        target_employee_id=payload.target_employee_id if payload.scope == GoalScope.INDIVIDUAL else None,
        metric_type=payload.metric_type,
        title=payload.title,
        target_value=payload.target_value,
        unit=payload.unit,
        period=payload.period,
        window_start=payload.window_start,
        window_end=payload.window_end,
        effective_from=payload.effective_from or date.today(),
        effective_to=payload.effective_to,
    )
    db.add(goal)
    db.flush()
    record_audit_log(
        db,
        actor=ctx.user,
        action="WELLNESS_GOAL_CREATED",
        entity_type="WellnessGoal",
        entity_id=goal.id,
        company_id=ctx.company_id,
        details={"metric": goal.metric_type.value, "scope": goal.scope.value, "target": str(goal.target_value)},
        request=request,
    )
    db.commit()
    db.refresh(goal)
    return goal


@router.patch("/wellness/goals/{goal_id}", response_model=WellnessGoalOut)
def update_wellness_goal(
    goal_id: uuid.UUID,
    payload: WellnessGoalUpdate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    goal = db.scalar(select(WellnessGoal).where(WellnessGoal.id == goal_id, WellnessGoal.company_id == ctx.company_id))
    if goal is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "GOAL_NOT_FOUND", "Wellness goal not found")
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(goal, k, v)
    record_audit_log(
        db,
        actor=ctx.user,
        action="WELLNESS_GOAL_UPDATED",
        entity_type="WellnessGoal",
        entity_id=goal.id,
        company_id=ctx.company_id,
        details={k: str(v) for k, v in updates.items()},
        request=request,
    )
    db.commit()
    db.refresh(goal)
    return goal


# --- Wellness Entries, Daily Score, Weekly & Historical Reports ---
@router.get("/wellness/entries")
def get_wellness_entries_and_summary(
    target_date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    metric_type: WellnessMetricType | None = None,
    data_source: WellnessDataSource | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ref_date = target_date or date.today()
    summary = compute_wellness_summary(db, ctx.company_id, ctx.user, ref_date)

    stmt = select(WellnessEntry).where(
        WellnessEntry.company_id == ctx.company_id,
        WellnessEntry.employee_id == ctx.user.id,
    )
    if date_from:
        stmt = stmt.where(WellnessEntry.entry_date >= date_from)
    if date_to:
        stmt = stmt.where(WellnessEntry.entry_date <= date_to)
    if metric_type:
        stmt = stmt.where(WellnessEntry.metric_type == metric_type)
    if data_source:
        stmt = stmt.where(WellnessEntry.data_source == data_source)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(WellnessEntry.entry_date.desc(), WellnessEntry.recorded_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "summary": summary,
        "entries": build_paginated([WellnessEntryOut.model_validate(r) for r in rows], total, page, page_size),
    }


@router.post("/wellness/entries", status_code=status.HTTP_201_CREATED)
def log_wellness_entry(
    payload: WellnessEntryCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    entry_day = payload.entry_date or date.today()
    resolved_goals = {g.metric_type: g for g in resolve_effective_goals(db, ctx.company_id, ctx.user, entry_day, GoalPeriod.DAILY)}
    matched_goal = resolved_goals.get(payload.metric_type)

    entry = WellnessEntry(
        company_id=ctx.company_id,
        employee_id=ctx.user.id,
        goal_id=matched_goal.id if matched_goal else None,
        metric_type=payload.metric_type,
        entry_date=entry_day,
        value=payload.value,
        unit=payload.unit,
        data_source=payload.data_source,
        external_sync_id=payload.external_sync_id,
        target_snapshot=matched_goal.target_value if matched_goal else None,
        notes=payload.notes,
    )
    db.add(entry)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_SYNC_ENTRY",
            "Automatic sync entry already recorded for this external_sync_id",
        ) from exc

    new_awards = evaluate_employee_rules(db, ctx.company_id, ctx.user, entry_day)
    db.commit()
    db.refresh(entry)
    return {
        "entry": WellnessEntryOut.model_validate(entry),
        "summary": compute_wellness_summary(db, ctx.company_id, ctx.user, entry_day),
        "newly_granted_awards": [str(a.id) for a in new_awards],
    }


@router.get("/wellness/analytics")
def wellness_analytics(
    target_date: date | None = None,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR, UserRole.MANAGER)),
    db: Session = Depends(get_db),
):
    ref_date = target_date or date.today()
    emp_stmt = select(User).where(User.company_id == ctx.company_id, User.is_active.is_(True))
    if ctx.role == UserRole.MANAGER:
        emp_stmt = emp_stmt.where(User.manager_id == ctx.user.id)
    employees = db.scalars(emp_stmt).all()

    scores = []
    for emp in employees:
        s = compute_wellness_summary(db, ctx.company_id, emp, ref_date)
        scores.append({"employee_id": str(emp.id), "full_name": emp.full_name, "wellness_score": s["wellness_score"]})

    source_counts = db.execute(
        select(WellnessEntry.data_source, func.count(WellnessEntry.id))
        .where(WellnessEntry.company_id == ctx.company_id, WellnessEntry.entry_date == ref_date)
        .group_by(WellnessEntry.data_source)
    ).all()

    avg_score = round(sum(x["wellness_score"] for x in scores) / len(scores), 1) if scores else 0.0
    return {
        "date": ref_date.isoformat(),
        "employee_count": len(employees),
        "average_wellness_score": avg_score,
        "source_breakdown": {src.value: cnt for src, cnt in source_counts},
        "team_scores": scores,
    }


# --- Configurable Challenges & 14-Day Challenge ---
@router.get("/challenges", response_model=list[ChallengeOut])
def list_challenges(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    challenges = db.scalars(
        select(WellnessChallenge)
        .where(WellnessChallenge.company_id == ctx.company_id, WellnessChallenge.is_global_template.is_(False))
        .order_by(WellnessChallenge.start_date.desc())
    ).all()
    return [ChallengeOut.model_validate(c) for c in challenges]


@router.post("/challenges", response_model=ChallengeOut, status_code=status.HTTP_201_CREATED)
def create_challenge(
    payload: ChallengeCreate,
    request: Request,
    ctx: TenantContext = Depends(require_roles(UserRole.COMPANY_ADMIN, UserRole.HR)),
    db: Session = Depends(get_db),
):
    ch = WellnessChallenge(
        company_id=ctx.company_id,
        is_global_template=False,
        title=payload.title,
        description=payload.description,
        duration_days=payload.duration_days,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status=payload.status,
        created_by=ctx.user.id,
    )
    db.add(ch)
    db.flush()
    for t in payload.tasks:
        db.add(
            ChallengeTask(
                company_id=ctx.company_id,
                challenge_id=ch.id,
                day_number=t.day_number,
                title=t.title,
                description=t.description,
                proof_type=t.proof_type,
                target_config=t.target_config,
                reward_rules=t.reward_rules,
            )
        )
    record_audit_log(
        db,
        actor=ctx.user,
        action="CHALLENGE_CREATED",
        entity_type="WellnessChallenge",
        entity_id=ch.id,
        company_id=ctx.company_id,
        details={"title": ch.title, "duration_days": ch.duration_days},
        request=request,
    )
    db.commit()
    db.refresh(ch)
    return ChallengeOut.model_validate(ch)


@router.get("/challenges/{challenge_id}")
def get_challenge_detail(
    challenge_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ch = db.scalar(
        select(WellnessChallenge).where(
            WellnessChallenge.id == challenge_id,
            WellnessChallenge.company_id == ctx.company_id,
        )
    )
    if ch is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "CHALLENGE_NOT_FOUND", "Challenge not found")

    tasks = db.scalars(
        select(ChallengeTask).where(ChallengeTask.challenge_id == ch.id).order_by(ChallengeTask.day_number.asc())
    ).all()

    standings_rows = db.execute(
        select(ChallengeParticipation, User.full_name)
        .join(User, User.id == ChallengeParticipation.employee_id)
        .where(
            ChallengeParticipation.company_id == ctx.company_id,
            ChallengeParticipation.challenge_id == ch.id,
        )
        .order_by(
            ChallengeParticipation.total_points.desc(),
            ChallengeParticipation.completion_pct.desc(),
            ChallengeParticipation.joined_at.asc(),
        )
    ).all()

    ranking = [
        {
            "rank": idx + 1,
            "employee_id": str(part.employee_id),
            "full_name": full_name,
            "total_points": part.total_points,
            "current_streak": part.current_streak,
            "completion_pct": float(part.completion_pct),
        }
        for idx, (part, full_name) in enumerate(standings_rows)
    ]

    my_part = next((part for part, _ in standings_rows if part.employee_id == ctx.user.id), None)
    my_completions = {}
    if my_part:
        comps = db.scalars(
            select(ChallengeCompletion).where(ChallengeCompletion.participation_id == my_part.id)
        ).all()
        for comp in comps:
            my_completions[str(comp.task_id)] = {
                "completion_date": comp.completion_date.isoformat(),
                "earned_tier": comp.earned_tier.value,
                "points_awarded": comp.points_awarded,
                "proof_value": float(comp.proof_value) if comp.proof_value is not None else None,
                "proof_file_id": comp.proof_file_path.split("/")[-1] if comp.proof_file_path else None,
            }

    return {
        "challenge": ChallengeOut.model_validate(ch),
        "participants_count": len(ranking),
        "my_participation": {
            "joined": my_part is not None,
            "total_points": my_part.total_points if my_part else 0,
            "current_streak": my_part.current_streak if my_part else 0,
            "completion_pct": float(my_part.completion_pct) if my_part else 0.0,
            "rank": next((r["rank"] for r in ranking if r["employee_id"] == str(ctx.user.id)), None),
        },
        "ranking": ranking,
        "goals": [
            {
                "id": str(t.id),
                "day_number": t.day_number,
                "title": t.title,
                "description": t.description,
                "proof_type": t.proof_type.value,
                "target_config": t.target_config,
                "reward_rules": t.reward_rules,
                "my_completion": my_completions.get(str(t.id)),
            }
            for t in tasks
        ],
    }


@router.post("/challenges/{challenge_id}/join", status_code=status.HTTP_201_CREATED)
def join_challenge(
    challenge_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ch = db.scalar(
        select(WellnessChallenge).where(
            WellnessChallenge.id == challenge_id,
            WellnessChallenge.company_id == ctx.company_id,
            WellnessChallenge.status == ChallengeStatus.ACTIVE,
        )
    )
    if ch is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "CHALLENGE_NOT_FOUND", "Active challenge not found")

    stmt = (
        pg_insert(ChallengeParticipation)
        .values(
            id=uuid.uuid4(),
            company_id=ctx.company_id,
            challenge_id=ch.id,
            employee_id=ctx.user.id,
        )
        .on_conflict_do_nothing(constraint="uq_challenge_participation")
        .returning(ChallengeParticipation.id)
    )
    inserted = db.scalar(stmt)
    db.commit()
    part = db.scalar(
        select(ChallengeParticipation).where(
            ChallengeParticipation.company_id == ctx.company_id,
            ChallengeParticipation.challenge_id == ch.id,
            ChallengeParticipation.employee_id == ctx.user.id,
        )
    )
    return {"participation_id": str(part.id), "newly_joined": inserted is not None}


@router.post("/challenges/{challenge_id}/tasks/{task_id}/complete")
async def complete_challenge_task(
    challenge_id: uuid.UUID,
    task_id: uuid.UUID,
    proof_value: float | None = Form(None),
    proof_text: str | None = Form(None),
    tagged_employee_id: uuid.UUID | None = Form(None),
    proof_file: UploadFile | None = File(None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ch = db.scalar(
        select(WellnessChallenge).where(WellnessChallenge.id == challenge_id, WellnessChallenge.company_id == ctx.company_id)
    )
    if ch is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "CHALLENGE_NOT_FOUND", "Challenge not found")
    task = db.scalar(
        select(ChallengeTask).where(ChallengeTask.id == task_id, ChallengeTask.challenge_id == ch.id)
    )
    if task is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "TASK_NOT_FOUND", "Challenge task not found")

    part = db.scalar(
        select(ChallengeParticipation).where(
            ChallengeParticipation.company_id == ctx.company_id,
            ChallengeParticipation.challenge_id == ch.id,
            ChallengeParticipation.employee_id == ctx.user.id,
        )
    )
    if part is None:
        raise AppError(status.HTTP_400_BAD_REQUEST, "NOT_ENROLLED", "Join the challenge before submitting task completions")

    if tagged_employee_id is not None:
        tagged = db.scalar(select(User).where(User.id == tagged_employee_id, User.company_id == ctx.company_id))
        if tagged is None:
            raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_TENANT_REFERENCE", "Tagged participant not found in your company")

    rel_path = None
    if proof_file is not None:
        raw = await proof_file.read()
        rel_path = save_proof_upload(ctx.company_id, proof_file.content_type, raw)

    today = date.today()
    existing = db.scalar(
        select(ChallengeCompletion).where(
            ChallengeCompletion.company_id == ctx.company_id,
            ChallengeCompletion.participation_id == part.id,
            ChallengeCompletion.task_id == task.id,
            ChallengeCompletion.completion_date == today,
        )
    )

    # Atomic tiered upgrade support (e.g., Day 4 uploading meal 2 or 3 increments meal count)
    effective_proof_val = proof_value
    if task.proof_type == ChallengeProofType.PHOTO and existing is not None and rel_path is not None:
        effective_proof_val = float(existing.proof_value or 1) + 1

    tier, points, norm_val = evaluate_challenge_task_submission(
        task,
        proof_value=effective_proof_val,
        proof_text=proof_text,
        has_file=(rel_path is not None or (existing is not None and existing.proof_file_path is not None)),
        tagged_employee_id=tagged_employee_id,
    )

    if existing is not None:
        existing.proof_value = Decimal(str(norm_val)) if norm_val is not None else existing.proof_value
        if proof_text is not None:
            existing.proof_text = proof_text
        if rel_path is not None:
            existing.proof_file_path = rel_path
        if tagged_employee_id is not None:
            existing.tagged_employee_id = tagged_employee_id
        existing.earned_tier = tier
        existing.points_awarded = points
        comp = existing
    else:
        comp = ChallengeCompletion(
            company_id=ctx.company_id,
            participation_id=part.id,
            task_id=task.id,
            employee_id=ctx.user.id,
            completion_date=today,
            proof_value=Decimal(str(norm_val)) if norm_val is not None else None,
            proof_text=proof_text,
            proof_file_path=rel_path,
            tagged_employee_id=tagged_employee_id,
            earned_tier=tier,
            points_awarded=points,
        )
        db.add(comp)
        db.flush()

    # Upsert points ledger for this completion (prevents double-counting while supporting tier upgrades)
    existing_ledger = db.scalar(
        select(EmployeePointsLedger).where(
            EmployeePointsLedger.company_id == ctx.company_id,
            EmployeePointsLedger.employee_id == ctx.user.id,
            EmployeePointsLedger.source_type == "CHALLENGE_COMPLETION",
            EmployeePointsLedger.source_id == comp.id,
        )
    )
    if existing_ledger:
        existing_ledger.points = points
    else:
        db.add(
            EmployeePointsLedger(
                company_id=ctx.company_id,
                employee_id=ctx.user.id,
                source_type="CHALLENGE_COMPLETION",
                source_id=comp.id,
                points=points,
                streak_day=task.day_number,
            )
        )

    if task.proof_type == ChallengeProofType.APPRECIATION_TAG and tagged_employee_id:
        db.add(
            Notification(
                company_id=ctx.company_id,
                user_id=tagged_employee_id,
                category=NotificationCategory.WELLNESS,
                title=f"Appreciation Note from {ctx.user.full_name}",
                body=proof_text or "Sent you an appreciation note!",
            )
        )

    total_tasks = db.scalar(select(func.count(ChallengeTask.id)).where(ChallengeTask.challenge_id == ch.id)) or 0
    db.flush()
    recalculate_participation_metrics(db, part, total_tasks)
    new_awards = evaluate_employee_rules(db, ctx.company_id, ctx.user, today)
    db.commit()

    return {
        "completion_id": str(comp.id),
        "earned_tier": comp.earned_tier.value,
        "points_awarded": comp.points_awarded,
        "total_challenge_points": part.total_points,
        "completion_pct": float(part.completion_pct),
        "proof_file_id": comp.proof_file_path.split("/")[-1] if comp.proof_file_path else None,
        "newly_granted_awards": [str(a.id) for a in new_awards],
    }


@router.get("/challenges/proofs/{file_id}")
def download_challenge_proof(
    file_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
):
    data, mime = read_proof_file(ctx.company_id, file_id)
    return Response(content=data, media_type=mime)
