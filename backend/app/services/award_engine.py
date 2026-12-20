"""Event-driven and batch Award Engine with PostgreSQL-enforced idempotency."""

from datetime import date, timedelta
import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import (
    AttendanceRecord,
    AttendanceStatus,
    AwardGrant,
    AwardGrantMode,
    AwardRule,
    AwardTier,
    AwardTriggerSource,
    ChallengeCompletion,
    ChallengeParticipation,
    EarnedCoinTier,
    EmployeePointsLedger,
    EvaluationPeriod,
    Notification,
    NotificationCategory,
    User,
    WellnessEntry,
    WellnessMetricType,
)
from app.services.wellness_calc import compute_wellness_summary, resolve_effective_goals


def get_period_key(period: EvaluationPeriod, ref_date: date, challenge_id: uuid.UUID | None = None) -> str:
    if period == EvaluationPeriod.DAILY:
        return f"daily:{ref_date.isoformat()}"
    if period == EvaluationPeriod.WEEKLY:
        iso = ref_date.isocalendar()
        return f"weekly:{iso.year}-W{iso.week:02d}"
    if period == EvaluationPeriod.MONTHLY:
        return f"monthly:{ref_date.year}-{ref_date.month:02d}"
    if period == EvaluationPeriod.CHALLENGE and challenge_id is not None:
        return f"challenge:{challenge_id}"
    return "onetime"


def check_rule_eligibility(
    db: Session,
    company_id: uuid.UUID,
    user: User,
    rule: AwardRule,
    ref_date: date,
) -> tuple[bool, str]:
    """Return (is_eligible, evaluation_period_key) for a rule and employee."""
    cfg = rule.threshold_config or {}
    period_key = get_period_key(rule.evaluation_period, ref_date)

    if rule.trigger_source == AwardTriggerSource.WELLNESS_GOAL:
        metric_name = cfg.get("metric_type")
        consecutive = int(cfg.get("consecutive_days", 1))
        min_ratio = float(cfg.get("min_ratio", 1.0))
        min_score = cfg.get("min_wellness_score")

        if min_score is not None:
            for offset in range(consecutive):
                d = ref_date - timedelta(days=offset)
                summary = compute_wellness_summary(db, company_id, user, d)
                if summary["wellness_score"] < float(min_score):
                    return False, period_key
            return True, period_key

        if metric_name:
            try:
                metric = WellnessMetricType(metric_name)
            except ValueError:
                return False, period_key
            for offset in range(consecutive):
                d = ref_date - timedelta(days=offset)
                goals = {g.metric_type: g for g in resolve_effective_goals(db, company_id, user, d)}
                goal = goals.get(metric)
                if goal is None or float(goal.target_value) <= 0:
                    return False, period_key
                total_logged = (
                    db.scalar(
                        select(func.coalesce(func.sum(WellnessEntry.value), 0)).where(
                            WellnessEntry.company_id == company_id,
                            WellnessEntry.employee_id == user.id,
                            WellnessEntry.metric_type == metric,
                            WellnessEntry.entry_date == d,
                        )
                    )
                    or 0
                )
                if float(total_logged) / float(goal.target_value) < min_ratio:
                    return False, period_key
            return True, period_key
        return False, period_key

    if rule.trigger_source == AwardTriggerSource.ATTENDANCE_STREAK:
        req_days = int(cfg.get("consecutive_days", 5))
        for offset in range(req_days):
            d = ref_date - timedelta(days=offset)
            rec = db.scalar(
                select(AttendanceRecord.id).where(
                    AttendanceRecord.company_id == company_id,
                    AttendanceRecord.employee_id == user.id,
                    AttendanceRecord.attendance_date == d,
                    AttendanceRecord.status.in_([AttendanceStatus.PRESENT, AttendanceStatus.LATE]),
                )
            )
            if rec is None:
                return False, period_key
        return True, period_key

    if rule.trigger_source == AwardTriggerSource.CHALLENGE_TASK:
        tier_req = cfg.get("earned_tier")
        stmt = select(ChallengeCompletion).where(
            ChallengeCompletion.company_id == company_id,
            ChallengeCompletion.employee_id == user.id,
        )
        if tier_req:
            stmt = stmt.where(ChallengeCompletion.earned_tier == EarnedCoinTier(tier_req))
        comp = db.scalar(stmt.order_by(ChallengeCompletion.completed_at.desc()))
        if comp is None:
            return False, period_key
        if rule.evaluation_period == EvaluationPeriod.CHALLENGE:
            period_key = f"task:{comp.task_id}"
        return True, period_key

    if rule.trigger_source == AwardTriggerSource.CHALLENGE_COMPLETION:
        min_pct = float(cfg.get("min_completion_pct", 100.0))
        part = db.scalar(
            select(ChallengeParticipation).where(
                ChallengeParticipation.company_id == company_id,
                ChallengeParticipation.employee_id == user.id,
                ChallengeParticipation.completion_pct >= min_pct,
            )
        )
        if part is None:
            return False, period_key
        return True, get_period_key(EvaluationPeriod.CHALLENGE, ref_date, challenge_id=part.challenge_id)

    if rule.trigger_source == AwardTriggerSource.MILESTONE:
        min_pts = int(cfg.get("min_total_points", 100))
        total_pts = (
            db.scalar(
                select(func.coalesce(func.sum(EmployeePointsLedger.points), 0)).where(
                    EmployeePointsLedger.company_id == company_id,
                    EmployeePointsLedger.employee_id == user.id,
                )
            )
            or 0
        )
        return int(total_pts) >= min_pts, period_key

    return False, period_key


def grant_award_idempotent(
    db: Session,
    *,
    company_id: uuid.UUID,
    employee_id: uuid.UUID,
    tier_id: uuid.UUID,
    rule_id: uuid.UUID | None,
    evaluation_period_key: str,
    grant_mode: AwardGrantMode,
    points_awarded: int,
    reward_benefit_snapshot: str | None = None,
    reason: str | None = None,
    granted_by: uuid.UUID | None = None,
) -> AwardGrant | None:
    """Insert AwardGrant idempotently; returns AwardGrant if newly inserted, None on duplicate conflict."""
    new_id = uuid.uuid4()
    if rule_id is not None:
        stmt = (
            pg_insert(AwardGrant)
            .values(
                id=new_id,
                company_id=company_id,
                employee_id=employee_id,
                tier_id=tier_id,
                rule_id=rule_id,
                evaluation_period_key=evaluation_period_key,
                grant_mode=grant_mode,
                granted_by=granted_by,
                points_awarded=points_awarded,
                reward_benefit_snapshot=reward_benefit_snapshot,
                reason=reason,
            )
            .on_conflict_do_nothing(
                index_elements=["company_id", "employee_id", "rule_id", "evaluation_period_key"],
                index_where=AwardGrant.rule_id.is_not(None),
            )
            .returning(AwardGrant.id)
        )
        inserted_id = db.scalar(stmt)
        if inserted_id is None:
            return None
        grant = db.get(AwardGrant, inserted_id)
    else:
        grant = AwardGrant(
            id=new_id,
            company_id=company_id,
            employee_id=employee_id,
            tier_id=tier_id,
            rule_id=None,
            evaluation_period_key=evaluation_period_key,
            grant_mode=grant_mode,
            granted_by=granted_by,
            points_awarded=points_awarded,
            reward_benefit_snapshot=reward_benefit_snapshot,
            reason=reason,
        )
        db.add(grant)
        db.flush()

    if points_awarded > 0:
        ledger_stmt = (
            pg_insert(EmployeePointsLedger)
            .values(
                id=uuid.uuid4(),
                company_id=company_id,
                employee_id=employee_id,
                source_type="AWARD_GRANT",
                source_id=grant.id,
                points=points_awarded,
                streak_day=0,
            )
            .on_conflict_do_nothing(constraint="uq_points_ledger_source")
        )
        db.execute(ledger_stmt)

    tier = db.get(AwardTier, tier_id)
    tier_name = tier.name if tier else "Award"
    db.add(
        Notification(
            company_id=company_id,
            user_id=employee_id,
            category=NotificationCategory.AWARD,
            title=f"{tier_name} Award Earned!",
            body=reason or f"You earned {tier_name} (+{points_awarded} pts).",
        )
    )
    return grant


def evaluate_employee_rules(
    db: Session,
    company_id: uuid.UUID,
    user: User,
    ref_date: date,
) -> list[AwardGrant]:
    rules = db.scalars(
        select(AwardRule).where(
            AwardRule.company_id == company_id,
            AwardRule.is_global_template.is_(False),
            AwardRule.is_active.is_(True),
            AwardRule.auto_grant.is_(True),
        )
    ).all()
    created: list[AwardGrant] = []
    for rule in rules:
        eligible, period_key = check_rule_eligibility(db, company_id, user, rule, ref_date)
        if not eligible:
            continue
        grant = grant_award_idempotent(
            db,
            company_id=company_id,
            employee_id=user.id,
            tier_id=rule.tier_id,
            rule_id=rule.id,
            evaluation_period_key=period_key,
            grant_mode=AwardGrantMode.AUTOMATIC,
            points_awarded=rule.points_value,
            reward_benefit_snapshot=rule.reward_benefit_text,
            reason=rule.name,
        )
        if grant is not None:
            created.append(grant)
    return created


def evaluate_company_rules(db: Session, company_id: uuid.UUID, ref_date: date) -> list[AwardGrant]:
    employees = db.scalars(select(User).where(User.company_id == company_id, User.is_active.is_(True))).all()
    all_created: list[AwardGrant] = []
    for emp in employees:
        all_created.extend(evaluate_employee_rules(db, company_id, emp, ref_date))
    return all_created
