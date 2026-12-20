"""Idempotent development/demo seed script.

WARNING: Seed credentials below are strictly for LOCAL / DEMO development use only.
Rotate or remove all seeded demo accounts before deploying to production.
"""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    Announcement,
    AnnouncementScope,
    AttendanceRecord,
    AttendanceStatus,
    AwardRule,
    AwardTier,
    AwardTriggerSource,
    ChallengeParticipation,
    ChallengeProofType,
    ChallengeStatus,
    ChallengeTask,
    Company,
    CompanyStatus,
    Department,
    Designation,
    EvaluationPeriod,
    GoalPeriod,
    GoalScope,
    Holiday,
    LeaveBalance,
    LeaveType,
    SubscriptionPlan,
    User,
    UserRole,
    WellnessChallenge,
    WellnessDataSource,
    WellnessEntry,
    WellnessGoal,
    WellnessMetricType,
)
from app.security import hash_password

CHALLENGE_14_DAYS_SEED = [
    (1, "Warm Water & Malasana", "Drink warm water after waking up; Practice Malasana squat.", ChallengeProofType.CHECKBOX, {"silver_points": 10}),
    (2, "Healthy Fat Addition", "Add healthy fats to the diet (Nuts / Seeds / Ghee).", ChallengeProofType.CHECKBOX, {"silver_points": 10}),
    (3, "Reading Habit", "Read 5 pages from a self-help book.", ChallengeProofType.CHECKBOX, {"silver_points": 10}),
    (
        4,
        "Plate Method Challenge",
        "50% Fiber / Vegetables, 25% Protein, 25% Carbohydrates. 1 Meal=Silver Coin, 2 Meals=Gold Coin, 3 Meals=Diamond.",
        ChallengeProofType.PHOTO,
        {"silver_min": 1, "gold_min": 2, "diamond_min": 3, "silver_points": 10, "gold_points": 20, "diamond_points": 30},
    ),
    (5, "Guided Breathwork", "Complete the Breathwork Session available in the app.", ChallengeProofType.DURATION_MINUTES, {"silver_points": 10}),
    (
        6,
        "Plank Challenge",
        "Hold plank: 1 Minute = Silver Coin, 2 Minutes = Gold Coin, 3 Minutes = Diamond.",
        ChallengeProofType.DURATION_MINUTES,
        {"silver_min": 1, "gold_min": 2, "diamond_min": 3, "silver_points": 10, "gold_points": 20, "diamond_points": 30},
    ),
    (7, "No Sugar Day", "Avoid added sugar for the entire day.", ChallengeProofType.CHECKBOX, {"silver_points": 10}),
    (8, "Gratitude Journaling", "Write 3 things you are grateful for.", ChallengeProofType.JOURNAL_3, {"silver_points": 10}),
    (9, "Chair Exercise Challenge", "Complete 3 sets of chair exercises.", ChallengeProofType.CHECKBOX, {"silver_points": 10}),
    (10, "Post-Meal Walk", "Walk for 10 minutes after every meal.", ChallengeProofType.WALK_MEALS, {"silver_points": 10}),
    (11, "Raw Vegetable Addition", "Add raw vegetables to at least one meal.", ChallengeProofType.CHECKBOX, {"silver_points": 10}),
    (12, "Anulom Vilom Practice", "Complete guided Anulom Vilom breathing session.", ChallengeProofType.DURATION_MINUTES, {"silver_points": 10}),
    (
        13,
        "Fasting Window Challenge",
        "16:8 reference: 12 Hours = Silver Coin, 14 Hours = Gold Coin, 16 Hours = Diamond.",
        ChallengeProofType.FASTING_HOURS,
        {"silver_min": 12, "gold_min": 14, "diamond_min": 16, "silver_points": 10, "gold_points": 20, "diamond_points": 30},
    ),
    (14, "Positive Impact Day", "Tag another participant and send a positive message or appreciation note.", ChallengeProofType.APPRECIATION_TAG, {"silver_points": 15}),
]


def _get_or_create_plan(db: Session, code: str, name: str, max_emp: int, features: dict) -> SubscriptionPlan:
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
    if plan:
        return plan
    plan = SubscriptionPlan(code=code, name=name, max_employees=max_emp, default_features=features)
    db.add(plan)
    db.flush()
    return plan


def _get_or_create_user(db: Session, *, email: str, password: str, full_name: str, role: UserRole, company_id=None, **kwargs) -> User:
    u = db.scalar(select(User).where(User.email == email))
    if u:
        return u
    u = User(
        company_id=company_id,
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        role=role,
        **kwargs,
    )
    db.add(u)
    db.flush()
    return u


def seed_all(db: Session) -> dict:
    starter = _get_or_create_plan(db, "STARTER", "Starter Plan", 50, {"attendance": True, "leave": True, "permissions": True, "wellness": True, "challenges": True, "awards": True})
    growth = _get_or_create_plan(db, "GROWTH", "Growth Plan", 250, {"attendance": True, "leave": True, "permissions": True, "wellness": True, "challenges": True, "awards": True, "health_connect": True})
    _get_or_create_plan(db, "ENTERPRISE", "Enterprise Plan", 5000, {"attendance": True, "leave": True, "permissions": True, "wellness": True, "challenges": True, "awards": True, "health_connect": True})

    # Super Admin (LOCAL/DEMO ONLY)
    legacy_sa = db.scalar(select(User).where(User.email == "superadmin@wellness-platform.local"))
    if legacy_sa:
        legacy_sa.email = "superadmin@wellnessplatform.com"
        db.flush()
    _get_or_create_user(
        db,
        email="superadmin@wellnessplatform.com",
        password="DemoSuper#2026",
        full_name="Platform Super Admin",
        role=UserRole.SUPER_ADMIN,
        company_id=None,
    )

    # Global Tier Templates
    for code, name, rank, pts, color, icon in [
        ("SILVER", "Silver Coin", 1, 10, "#94A3B8", "silver-coin"),
        ("GOLD", "Gold Coin", 2, 100, "#D97706", "gold-coin"),
        ("DIAMOND", "Diamond", 3, 300, "#06B6D4", "diamond-coin"),
    ]:
        if not db.scalar(select(AwardTier).where(AwardTier.is_global_template.is_(True), AwardTier.code == code)):
            db.add(
                AwardTier(
                    company_id=None,
                    is_global_template=True,
                    code=code,
                    name=name,
                    rank_order=rank,
                    min_points_required=pts,
                    badge_color=color,
                    icon_key=icon,
                )
            )

    companies_spec = [
        {
            "name": "Apex Health Corp",
            "slug": "apex-health",
            "domain": "apexhealth.com",
            "plan": growth,
            "depts": [("Engineering", "ENG"), ("People Operations", "HR"), ("Operations", "OPS")],
        },
        {
            "name": "Vertex Logistics Ltd",
            "slug": "vertex-logistics",
            "domain": "vertexlogistics.com",
            "plan": starter,
            "depts": [("Logistics", "LOG"), ("People Operations", "HR")],
        },
    ]

    today = date.today()
    for cspec in companies_spec:
        comp = db.scalar(select(Company).where(Company.slug == cspec["slug"]))
        if not comp:
            comp = Company(
                name=cspec["name"],
                slug=cspec["slug"],
                plan_id=cspec["plan"].id,
                status=CompanyStatus.ACTIVE,
                timezone="UTC",
                feature_flags=dict(cspec["plan"].default_features),
            )
            db.add(comp)
            db.flush()

        depts = {}
        for dname, dcode in cspec["depts"]:
            d = db.scalar(select(Department).where(Department.company_id == comp.id, Department.code == dcode))
            if not d:
                d = Department(company_id=comp.id, name=dname, code=dcode)
                db.add(d)
                db.flush()
            depts[dcode] = d

        desigs = {}
        for title in ["Software Engineer", "Team Manager", "HR Specialist", "Operations Lead"]:
            des = db.scalar(select(Designation).where(Designation.company_id == comp.id, Designation.title == title))
            if not des:
                des = Designation(company_id=comp.id, title=title)
                db.add(des)
                db.flush()
            desigs[title] = des

        primary_dept = next(iter(depts.values()))
        dom = cspec["domain"]
        adm = _get_or_create_user(db, email=f"admin@{dom}", password="DemoPass#2026", full_name=f"{cspec['name']} Admin", role=UserRole.COMPANY_ADMIN, company_id=comp.id, employee_code="ADM-01", department_id=primary_dept.id, designation_id=desigs["Operations Lead"].id)
        hr = _get_or_create_user(db, email=f"hr@{dom}", password="DemoPass#2026", full_name=f"{cspec['name']} HR", role=UserRole.HR, company_id=comp.id, employee_code="HR-01", department_id=depts["HR"].id, designation_id=desigs["HR Specialist"].id)
        mgr = _get_or_create_user(db, email=f"manager@{dom}", password="DemoPass#2026", full_name=f"{cspec['name']} Manager", role=UserRole.MANAGER, company_id=comp.id, employee_code="MGR-01", department_id=primary_dept.id, designation_id=desigs["Team Manager"].id)
        emps = [
            _get_or_create_user(db, email=f"emp{i}@{dom}", password="DemoPass#2026", full_name=f"{cspec['name']} Employee {i}", role=UserRole.EMPLOYEE, company_id=comp.id, employee_code=f"EMP-0{i}", department_id=primary_dept.id, designation_id=desigs["Software Engineer"].id, manager_id=mgr.id)
            for i in range(1, 4)
        ]

        # Leave types & balances
        for lcode, lname, quota in [("ANNUAL", "Annual Leave", 15), ("SICK", "Sick Leave", 10), ("CASUAL", "Casual Leave", 5)]:
            lt = db.scalar(select(LeaveType).where(LeaveType.company_id == comp.id, LeaveType.code == lcode))
            if not lt:
                lt = LeaveType(company_id=comp.id, code=lcode, name=lname, annual_quota_days=Decimal(quota))
                db.add(lt)
                db.flush()
            for u in [adm, hr, mgr, *emps]:
                if not db.scalar(select(LeaveBalance).where(LeaveBalance.company_id == comp.id, LeaveBalance.employee_id == u.id, LeaveBalance.leave_type_id == lt.id, LeaveBalance.year == today.year)):
                    db.add(LeaveBalance(company_id=comp.id, employee_id=u.id, leave_type_id=lt.id, year=today.year, allocated_days=Decimal(quota)))

        # Holidays & Announcement
        if not db.scalar(select(Holiday).where(Holiday.company_id == comp.id, Holiday.holiday_date == date(today.year, 12, 25))):
            db.add(Holiday(company_id=comp.id, holiday_date=date(today.year, 12, 25), name="Christmas Day"))
        if not db.scalar(select(Announcement).where(Announcement.company_id == comp.id)):
            db.add(Announcement(company_id=comp.id, title="14-Day Holistic Wellness Challenge Live!", body="Join the 14-day challenge and earn Silver, Gold, and Diamond awards.", target_scope=AnnouncementScope.COMPANY, published_by=hr.id))

        # Default Wellness Goals (Brief §4)
        default_goals = [
            (WellnessMetricType.STEPS, "Daily Steps", Decimal("6000"), "steps", GoalPeriod.DAILY, None, None),
            (WellnessMetricType.SLEEP_HOURS, "Daily Sleep", Decimal("7"), "hours", GoalPeriod.DAILY, None, None),
            (WellnessMetricType.WATER_ML, "Daily Water Intake", Decimal("2500"), "ml", GoalPeriod.DAILY, None, None),
            (WellnessMetricType.WORKOUT_KCAL, "Workout", Decimal("100"), "kcal", GoalPeriod.DAILY, None, None),
            (WellnessMetricType.MEAL_BREAKFAST, "Eat Breakfast on Time", Decimal("1"), "check-in", GoalPeriod.DAILY, time(4, 0), time(10, 30)),
            (WellnessMetricType.MEAL_LUNCH, "Eat Lunch on Time", Decimal("1"), "check-in", GoalPeriod.DAILY, time(12, 0), time(14, 0)),
            (WellnessMetricType.MEAL_DINNER, "Eat Dinner on Time", Decimal("1"), "check-in", GoalPeriod.DAILY, time(18, 0), time(21, 0)),
            (WellnessMetricType.STEPS, "Weekly Steps Goal", Decimal("42000"), "steps", GoalPeriod.WEEKLY, None, None),
        ]
        for metric, title, target, unit, period, wstart, wend in default_goals:
            if not db.scalar(select(WellnessGoal).where(WellnessGoal.company_id == comp.id, WellnessGoal.metric_type == metric, WellnessGoal.period == period, WellnessGoal.scope == GoalScope.COMPANY)):
                db.add(
                    WellnessGoal(
                        company_id=comp.id,
                        scope=GoalScope.COMPANY,
                        metric_type=metric,
                        title=title,
                        target_value=target,
                        unit=unit,
                        period=period,
                        window_start=wstart,
                        window_end=wend,
                        effective_from=today - timedelta(days=7),
                    )
                )

        # 14-Day Wellness Challenge (Reference Page 10)
        ch = db.scalar(select(WellnessChallenge).where(WellnessChallenge.company_id == comp.id, WellnessChallenge.title == "14-Day Holistic Wellness Challenge"))
        if not ch:
            ch = WellnessChallenge(
                company_id=comp.id,
                title="14-Day Holistic Wellness Challenge",
                description="14-day guided holistic wellness challenge featuring Silver, Gold, and Diamond tier rewards.",
                duration_days=14,
                start_date=today - timedelta(days=3),
                end_date=today + timedelta(days=10),
                status=ChallengeStatus.ACTIVE,
                created_by=hr.id,
            )
            db.add(ch)
            db.flush()
            for day_num, ttitle, tdesc, ptype, rrules in CHALLENGE_14_DAYS_SEED:
                db.add(
                    ChallengeTask(
                        company_id=comp.id,
                        challenge_id=ch.id,
                        day_number=day_num,
                        title=ttitle,
                        description=tdesc,
                        proof_type=ptype,
                        reward_rules=rrules,
                    )
                )
            db.flush()
            for emp in emps:
                db.add(ChallengeParticipation(company_id=comp.id, challenge_id=ch.id, employee_id=emp.id))

        # Silver / Gold / Diamond Award Tiers & Rules
        tiers_by_code = {}
        for code, name, rank, pts, color, icon in [
            ("SILVER", "Silver Coin", 1, 10, "#94A3B8", "silver-coin"),
            ("GOLD", "Gold Coin", 2, 100, "#D97706", "gold-coin"),
            ("DIAMOND", "Diamond", 3, 300, "#06B6D4", "diamond-coin"),
        ]:
            t = db.scalar(select(AwardTier).where(AwardTier.company_id == comp.id, AwardTier.code == code))
            if not t:
                t = AwardTier(company_id=comp.id, code=code, name=name, rank_order=rank, min_points_required=pts, badge_color=color, icon_key=icon)
                db.add(t)
                db.flush()
            tiers_by_code[code] = t

        rules_seed = [
            ("Daily Steps Target Met", tiers_by_code["SILVER"].id, AwardTriggerSource.WELLNESS_GOAL, EvaluationPeriod.DAILY, {"metric_type": "STEPS", "min_ratio": 1.0}, 15, "Silver Wellness Badge"),
            ("High Daily Wellness Score (85%+)", tiers_by_code["GOLD"].id, AwardTriggerSource.WELLNESS_GOAL, EvaluationPeriod.DAILY, {"min_wellness_score": 85}, 40, "Healthy Cafe Voucher"),
            ("5-Day Attendance Streak", tiers_by_code["GOLD"].id, AwardTriggerSource.ATTENDANCE_STREAK, EvaluationPeriod.WEEKLY, {"consecutive_days": 5}, 50, "Priority Parking / Remote Perk"),
            ("14-Day Challenge Finisher", tiers_by_code["DIAMOND"].id, AwardTriggerSource.CHALLENGE_COMPLETION, EvaluationPeriod.CHALLENGE, {"min_completion_pct": 100}, 150, "Half-Day Wellness Pass"),
        ]
        for rname, tid, tsrc, eper, tcfg, pts, benefit in rules_seed:
            if not db.scalar(select(AwardRule).where(AwardRule.company_id == comp.id, AwardRule.name == rname)):
                db.add(AwardRule(company_id=comp.id, tier_id=tid, name=rname, trigger_source=tsrc, evaluation_period=eper, threshold_config=tcfg, points_value=pts, reward_benefit_text=benefit))

        # Sample Wellness Entry (yesterday) & Attendance for emp1
        if not db.scalar(select(WellnessEntry).where(WellnessEntry.company_id == comp.id, WellnessEntry.employee_id == emps[0].id)):
            db.add(WellnessEntry(company_id=comp.id, employee_id=emps[0].id, metric_type=WellnessMetricType.STEPS, entry_date=today - timedelta(days=1), value=Decimal("6420"), unit="steps", data_source=WellnessDataSource.AUTO_HEALTH_CONNECT, external_sync_id="seed-hc-1", target_snapshot=Decimal("6000")))
            db.add(WellnessEntry(company_id=comp.id, employee_id=emps[0].id, metric_type=WellnessMetricType.WATER_ML, entry_date=today - timedelta(days=1), value=Decimal("2500"), unit="ml", data_source=WellnessDataSource.MANUAL, target_snapshot=Decimal("2500")))
        if not db.scalar(select(AttendanceRecord).where(AttendanceRecord.company_id == comp.id, AttendanceRecord.employee_id == emps[0].id, AttendanceRecord.attendance_date == today - timedelta(days=1))):
            ci = datetime.now(timezone.utc) - timedelta(days=1, hours=9)
            co = ci + timedelta(hours=8, minutes=30)
            db.add(AttendanceRecord(company_id=comp.id, employee_id=emps[0].id, attendance_date=today - timedelta(days=1), check_in_at=ci, check_out_at=co, working_minutes=510, status=AttendanceStatus.PRESENT))

    db.commit()
    return {"status": "seeded", "companies": [c["slug"] for c in companies_spec]}


if __name__ == "__main__":
    with SessionLocal() as session:
        res = seed_all(session)
        print("Seed complete (LOCAL/DEMO credentials only — rotate in production):", res)
