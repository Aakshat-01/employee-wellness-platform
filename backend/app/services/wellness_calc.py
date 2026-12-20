"""Dynamic wellness goal resolution, score calculation, challenge evaluation, and proof storage."""

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import json
import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    ChallengeCompletion,
    ChallengeParticipation,
    ChallengeTask,
    EarnedCoinTier,
    GoalPeriod,
    GoalScope,
    User,
    WellnessDataSource,
    WellnessEntry,
    WellnessGoal,
    WellnessMetricType,
)
from app.security import AppError

ALLOWED_IMAGE_MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def _detect_image_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def save_proof_upload(company_id: uuid.UUID, content_type: str | None, data: bytes) -> str:
    """Validate (<=5MB, JPEG/PNG/WebP magic bytes) and store proof image via storage adapter."""
    if len(data) == 0:
        raise AppError(status.HTTP_400_BAD_REQUEST, "EMPTY_PROOF_FILE", "Uploaded proof file is empty")
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "PROOF_FILE_TOO_LARGE",
            f"Proof file exceeds {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit",
        )
    detected = _detect_image_type(data)
    if detected is None or (content_type and content_type.lower() not in ALLOWED_IMAGE_MIME_TO_EXT):
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_PROOF_FILE_TYPE",
            "Only JPEG, PNG, and WEBP images are supported",
        )

    ext = ALLOWED_IMAGE_MIME_TO_EXT[detected]
    file_id = f"{uuid.uuid4()}.{ext}"
    rel_path = f"{company_id}/{file_id}"
    dest = Path(settings.UPLOAD_DIR) / str(company_id)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / file_id).write_bytes(data)
    return rel_path


def read_proof_file(company_id: uuid.UUID, file_id: str) -> tuple[bytes, str]:
    """Read a company-scoped proof file safely; prevents path traversal and cross-tenant access."""
    safe_name = Path(file_id).name
    if safe_name != file_id:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_FILE_ID", "Invalid proof file identifier")
    target = Path(settings.UPLOAD_DIR) / str(company_id) / safe_name
    if not target.exists() or not target.is_file():
        raise AppError(status.HTTP_404_NOT_FOUND, "PROOF_NOT_FOUND", "Proof file not found")
    suffix = target.suffix.lower()
    mime = "image/jpeg" if suffix == ".jpg" else "image/png" if suffix == ".png" else "image/webp"
    return target.read_bytes(), mime


def resolve_effective_goals(
    db: Session,
    company_id: uuid.UUID,
    user: User,
    target_date: date,
    period: GoalPeriod | None = None,
) -> list[WellnessGoal]:
    """Resolve active goals with precedence: INDIVIDUAL > DEPARTMENT > COMPANY."""
    stmt = select(WellnessGoal).where(
        WellnessGoal.company_id == company_id,
        WellnessGoal.is_global_template.is_(False),
        WellnessGoal.is_active.is_(True),
        WellnessGoal.effective_from <= target_date,
        (WellnessGoal.effective_to.is_(None) | (WellnessGoal.effective_to >= target_date)),
    )
    if period is not None:
        stmt = stmt.where(WellnessGoal.period == period)

    candidates = db.scalars(stmt).all()
    best: dict[tuple[WellnessMetricType, GoalPeriod], tuple[int, WellnessGoal]] = {}
    for g in candidates:
        prio = 0
        if g.scope == GoalScope.INDIVIDUAL and g.target_employee_id == user.id:
            prio = 3
        elif g.scope == GoalScope.DEPARTMENT and user.department_id and g.target_department_id == user.department_id:
            prio = 2
        elif g.scope == GoalScope.COMPANY:
            prio = 1
        if prio == 0:
            continue
        key = (g.metric_type, g.period)
        if key not in best or prio > best[key][0]:
            best[key] = (prio, g)

    return [pair[1] for pair in sorted(best.values(), key=lambda x: (x[1].period.value, x[1].metric_type.value))]


def compute_wellness_summary(
    db: Session,
    company_id: uuid.UUID,
    user: User,
    target_date: date,
) -> dict:
    """Compute daily & weekly goal progress, source attribution, and normalized 0-100 wellness score."""
    daily_goals = resolve_effective_goals(db, company_id, user, target_date, GoalPeriod.DAILY)
    weekly_goals = resolve_effective_goals(db, company_id, user, target_date, GoalPeriod.WEEKLY)

    daily_entries = db.scalars(
        select(WellnessEntry).where(
            WellnessEntry.company_id == company_id,
            WellnessEntry.employee_id == user.id,
            WellnessEntry.entry_date == target_date,
        )
    ).all()

    by_metric: dict[WellnessMetricType, float] = {}
    sources_by_metric: dict[WellnessMetricType, set[str]] = {}
    for e in daily_entries:
        by_metric[e.metric_type] = by_metric.get(e.metric_type, 0.0) + float(e.value)
        sources_by_metric.setdefault(e.metric_type, set()).add(e.data_source.value)

    daily_progress = []
    ratios = []
    for g in daily_goals:
        logged = by_metric.get(g.metric_type, 0.0)
        target = float(g.target_value)
        ratio = min(1.0, logged / target) if target > 0 else 0.0
        ratios.append(ratio)
        pct = round(ratio * 100, 1)
        srcs = sorted(sources_by_metric.get(g.metric_type, set()))
        daily_progress.append(
            {
                "goal_id": str(g.id),
                "scope": g.scope.value,
                "metric_type": g.metric_type.value,
                "title": g.title,
                "target_value": target,
                "logged_value": round(logged, 2),
                "unit": g.unit,
                "completion_pct": pct,
                "window_start": g.window_start.isoformat() if g.window_start else None,
                "window_end": g.window_end.isoformat() if g.window_end else None,
                "sources": srcs,
            }
        )

    wellness_score = round((sum(ratios) / len(ratios)) * 100, 1) if ratios else 0.0

    # Weekly progress (Monday -> Sunday containing target_date)
    week_start = target_date - timedelta(days=target_date.weekday())
    week_end = week_start + timedelta(days=6)
    weekly_entries = db.scalars(
        select(WellnessEntry).where(
            WellnessEntry.company_id == company_id,
            WellnessEntry.employee_id == user.id,
            WellnessEntry.entry_date >= week_start,
            WellnessEntry.entry_date <= week_end,
        )
    ).all()
    weekly_by_metric: dict[WellnessMetricType, float] = {}
    for e in weekly_entries:
        weekly_by_metric[e.metric_type] = weekly_by_metric.get(e.metric_type, 0.0) + float(e.value)

    weekly_progress = []
    for g in weekly_goals:
        logged = weekly_by_metric.get(g.metric_type, 0.0)
        target = float(g.target_value)
        pct = round(min(1.0, logged / target) * 100, 1) if target > 0 else 0.0
        weekly_progress.append(
            {
                "goal_id": str(g.id),
                "scope": g.scope.value,
                "metric_type": g.metric_type.value,
                "title": g.title,
                "target_value": target,
                "logged_value": round(logged, 2),
                "unit": g.unit,
                "completion_pct": pct,
                "week_start": week_start.isoformat(),
                "week_end": week_end.isoformat(),
            }
        )

    return {
        "date": target_date.isoformat(),
        "wellness_score": wellness_score,
        "daily_goals": daily_progress,
        "weekly_goals": weekly_progress,
    }


def evaluate_challenge_task_submission(
    task: ChallengeTask,
    *,
    proof_value: float | None,
    proof_text: str | None,
    has_file: bool,
    tagged_employee_id: uuid.UUID | None,
) -> tuple[EarnedCoinTier, int, float | None]:
    """Validate task proof input and return (earned_tier, points_awarded, normalized_proof_value)."""
    rules = task.reward_rules or {}
    pt = task.proof_type.value

    if pt == "PHOTO":
        if not has_file and (proof_value is None or proof_value < 1):
            raise AppError(status.HTTP_400_BAD_REQUEST, "PROOF_PHOTO_REQUIRED", "Meal photo upload is required")
        meals = int(proof_value or 1)
        if meals >= int(rules.get("diamond_min", 3)):
            return EarnedCoinTier.DIAMOND, int(rules.get("diamond_points", 30)), float(meals)
        if meals >= int(rules.get("gold_min", 2)):
            return EarnedCoinTier.GOLD, int(rules.get("gold_points", 20)), float(meals)
        return EarnedCoinTier.SILVER, int(rules.get("silver_points", 10)), float(meals)

    if pt == "DURATION_MINUTES":
        mins = float(proof_value or 0)
        if "diamond_min" in rules or "gold_min" in rules:
            if mins < float(rules.get("silver_min", 1)):
                raise AppError(status.HTTP_400_BAD_REQUEST, "DURATION_TOO_LOW", "Minimum duration not met")
            if mins >= float(rules.get("diamond_min", 3)):
                return EarnedCoinTier.DIAMOND, int(rules.get("diamond_points", 30)), mins
            if mins >= float(rules.get("gold_min", 2)):
                return EarnedCoinTier.GOLD, int(rules.get("gold_points", 20)), mins
            return EarnedCoinTier.SILVER, int(rules.get("silver_points", 10)), mins
        return EarnedCoinTier.SILVER, int(rules.get("silver_points", 10)), mins if mins > 0 else 1.0

    if pt == "FASTING_HOURS":
        hrs = float(proof_value or 0)
        if hrs < float(rules.get("silver_min", 12)):
            raise AppError(status.HTTP_400_BAD_REQUEST, "FASTING_TOO_SHORT", "Minimum 12 fasting hours required")
        if hrs >= float(rules.get("diamond_min", 16)):
            return EarnedCoinTier.DIAMOND, int(rules.get("diamond_points", 30)), hrs
        if hrs >= float(rules.get("gold_min", 14)):
            return EarnedCoinTier.GOLD, int(rules.get("gold_points", 20)), hrs
        return EarnedCoinTier.SILVER, int(rules.get("silver_points", 10)), hrs

    if pt == "JOURNAL_3":
        items: list[str] = []
        if proof_text:
            try:
                parsed = json.loads(proof_text)
                if isinstance(parsed, list):
                    items = [str(x).strip() for x in parsed if str(x).strip()]
            except json.JSONDecodeError:
                items = [line.strip() for line in proof_text.splitlines() if line.strip()]
        if len(items) < 3:
            raise AppError(status.HTTP_400_BAD_REQUEST, "JOURNAL_REQUIRES_3", "Please provide 3 gratitude entries")
        return EarnedCoinTier.SILVER, int(rules.get("silver_points", 10)), 3.0

    if pt == "APPRECIATION_TAG":
        if tagged_employee_id is None or not (proof_text and proof_text.strip()):
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "APPRECIATION_REQUIRED",
                "Select a teammate to tag and include an appreciation note",
            )
        return EarnedCoinTier.SILVER, int(rules.get("silver_points", 15)), 1.0

    return EarnedCoinTier.SILVER, int(rules.get("silver_points", 10)), 1.0


def recalculate_participation_metrics(db: Session, participation: ChallengeParticipation, total_tasks: int) -> None:
    rows = db.execute(
        select(ChallengeCompletion.task_id, ChallengeCompletion.points_awarded, ChallengeTask.day_number)
        .join(ChallengeTask, ChallengeTask.id == ChallengeCompletion.task_id)
        .where(ChallengeCompletion.participation_id == participation.id)
    ).all()
    total_pts = sum(r.points_awarded for r in rows)
    distinct_tasks = {r.task_id for r in rows}
    days = sorted({r.day_number for r in rows})
    streak = 0
    if days:
        streak = 1
        for i in range(len(days) - 1, 0, -1):
            if days[i] - days[i - 1] == 1:
                streak += 1
            else:
                break

    participation.total_points = total_pts
    participation.current_streak = streak
    participation.completion_pct = Decimal(
        str(round((len(distinct_tasks) / total_tasks) * 100, 2)) if total_tasks > 0 else "0.00"
    )
