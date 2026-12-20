"""Automated tests for Phase C: Dynamic Wellness Goals, Sources, 14-Day Challenge, Award Idempotency & Isolation."""

from datetime import date, timedelta
import json

from app.seed import CHALLENGE_14_DAYS_SEED
from tests.conftest import login_headers

PNG_MAGIC = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_goal_precedence_dynamic_updates_and_data_sources(client, seeded_tenants):
    hr_a_h, _ = login_headers(client, "hr@apexhealth.com")
    emp1_a_h, _ = login_headers(client, "emp1@apexhealth.com")
    emp2_a_h, _ = login_headers(client, "emp2@apexhealth.com")
    dept_a_id = str(seeded_tenants["A"]["department"].id)
    emp1_a_id = str(seeded_tenants["A"]["emp1"].id)
    today_str = date.today().isoformat()

    # 1. Company-wide goal (6,000 steps) + water (2,500 ml) + weekly steps (42,000)
    g_comp = client.post(
        "/api/v1/wellness/goals",
        headers=hr_a_h,
        json={"scope": "COMPANY", "metric_type": "STEPS", "title": "Company Steps", "target_value": 6000, "unit": "steps", "period": "DAILY"},
    )
    assert g_comp.status_code == 201
    client.post(
        "/api/v1/wellness/goals",
        headers=hr_a_h,
        json={"scope": "COMPANY", "metric_type": "WATER_ML", "title": "Water", "target_value": 2500, "unit": "ml", "period": "DAILY"},
    )
    client.post(
        "/api/v1/wellness/goals",
        headers=hr_a_h,
        json={"scope": "COMPANY", "metric_type": "STEPS", "title": "Weekly Steps", "target_value": 42000, "unit": "steps", "period": "WEEKLY"},
    )

    # 2. Department override (8,000 steps) -> applies to emp1 & emp2 in ENG
    g_dept = client.post(
        "/api/v1/wellness/goals",
        headers=hr_a_h,
        json={"scope": "DEPARTMENT", "target_department_id": dept_a_id, "metric_type": "STEPS", "title": "Eng Steps", "target_value": 8000, "unit": "steps", "period": "DAILY"},
    )
    assert g_dept.status_code == 201
    emp2_goals = client.get("/api/v1/wellness/goals", headers=emp2_a_h).json()["goals"]
    emp2_steps = next(g for g in emp2_goals if g["metric_type"] == "STEPS" and g["period"] == "DAILY")
    assert float(emp2_steps["target_value"]) == 8000.0
    assert emp2_steps["scope"] == "DEPARTMENT"

    # 3. Individual override (10,000 steps) -> applies ONLY to emp1 (Individual > Department > Company)
    g_ind = client.post(
        "/api/v1/wellness/goals",
        headers=hr_a_h,
        json={"scope": "INDIVIDUAL", "target_employee_id": emp1_a_id, "metric_type": "STEPS", "title": "Emp1 Steps", "target_value": 10000, "unit": "steps", "period": "DAILY"},
    )
    assert g_ind.status_code == 201
    emp1_goals = client.get("/api/v1/wellness/goals", headers=emp1_a_h).json()["goals"]
    emp1_steps = next(g for g in emp1_goals if g["metric_type"] == "STEPS" and g["period"] == "DAILY")
    assert float(emp1_steps["target_value"]) == 10000.0
    assert emp1_steps["scope"] == "INDIVIDUAL"

    # 4. Log AUTO_HEALTH_CONNECT steps (5,000 -> 50% of 10,000) & MANUAL water (2,500 -> 100%)
    e1 = client.post(
        "/api/v1/wellness/entries",
        headers=emp1_a_h,
        json={"metric_type": "STEPS", "value": 5000, "unit": "steps", "data_source": "AUTO_HEALTH_CONNECT", "external_sync_id": "hc-sync-1"},
    )
    assert e1.status_code == 201
    assert e1.json()["entry"]["data_source"] == "AUTO_HEALTH_CONNECT"

    # Duplicate external_sync_id blocked -> prevents double-counting Health Connect syncs
    dup_sync = client.post(
        "/api/v1/wellness/entries",
        headers=emp1_a_h,
        json={"metric_type": "STEPS", "value": 5000, "unit": "steps", "data_source": "AUTO_HEALTH_CONNECT", "external_sync_id": "hc-sync-1"},
    )
    assert dup_sync.status_code == 409
    assert dup_sync.json()["error"]["code"] == "DUPLICATE_SYNC_ENTRY"

    # Manual entry fallback always works
    e2 = client.post(
        "/api/v1/wellness/entries",
        headers=emp1_a_h,
        json={"metric_type": "WATER_ML", "value": 2500, "unit": "ml", "data_source": "MANUAL"},
    )
    assert e2.status_code == 201
    summary = e2.json()["summary"]
    # Equal-weighted average of 50% steps + 100% water = 75.0
    assert summary["wellness_score"] == 75.0
    assert summary["weekly_goals"][0]["logged_value"] == 5000.0

    # 5. Dynamic goal update via API reflects immediately on next fetch & score recalculates
    upd = client.patch(f"/api/v1/wellness/goals/{g_ind.json()['id']}", headers=hr_a_h, json={"target_value": 5000})
    assert upd.status_code == 200
    after = client.get(f"/api/v1/wellness/entries?date_from={today_str}&date_to={today_str}", headers=emp1_a_h).json()
    assert after["summary"]["wellness_score"] == 100.0
    assert after["entries"]["total"] == 2


def test_14_day_challenge_proofs_tiers_and_leaderboard(client, seeded_tenants):
    hr_a_h, _ = login_headers(client, "hr@apexhealth.com")
    emp1_a_h, _ = login_headers(client, "emp1@apexhealth.com")
    emp2_a_h, _ = login_headers(client, "emp2@apexhealth.com")
    emp2_a_id = str(seeded_tenants["A"]["emp2"].id)

    # Create full 14-day challenge from canonical seed definition
    tasks_payload = [
        {"day_number": d, "title": t, "description": desc, "proof_type": pt.value, "reward_rules": rr}
        for d, t, desc, pt, rr in CHALLENGE_14_DAYS_SEED
    ]
    ch_res = client.post(
        "/api/v1/challenges",
        headers=hr_a_h,
        json={
            "title": "14-Day Holistic Challenge",
            "description": "Seeded 14-day challenge",
            "duration_days": 14,
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=13)).isoformat(),
            "tasks": tasks_payload,
        },
    )
    assert ch_res.status_code == 201
    ch_id = ch_res.json()["id"]

    # Configurable duration verified: 25-day challenge also accepted
    ch25 = client.post(
        "/api/v1/challenges",
        headers=hr_a_h,
        json={
            "title": "25-Day Custom Challenge",
            "duration_days": 25,
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=24)).isoformat(),
            "tasks": [],
        },
    )
    assert ch25.status_code == 201

    # Both employees join
    assert client.post(f"/api/v1/challenges/{ch_id}/join", headers=emp1_a_h).status_code == 201
    assert client.post(f"/api/v1/challenges/{ch_id}/join", headers=emp2_a_h).status_code == 201

    detail = client.get(f"/api/v1/challenges/{ch_id}", headers=emp1_a_h).json()
    tasks_by_day = {g["day_number"]: g for g in detail["goals"]}
    assert len(tasks_by_day) == 14

    # Day 4 Photo upload validation: reject bad MIME & >5MB
    day4_id = tasks_by_day[4]["id"]
    bad_mime = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day4_id}/complete",
        headers=emp1_a_h,
        files={"proof_file": ("bad.txt", b"not-an-image", "text/plain")},
    )
    assert bad_mime.status_code == 400

    too_big = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day4_id}/complete",
        headers=emp1_a_h,
        files={"proof_file": ("big.png", PNG_MAGIC + b"\x00" * (5 * 1024 * 1024 + 10), "image/png")},
    )
    assert too_big.status_code == 400
    assert too_big.json()["error"]["code"] == "PROOF_FILE_TOO_LARGE"

    # Day 4 Meal 1 -> SILVER, Meal 2 -> GOLD, Meal 3 -> DIAMOND
    m1 = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day4_id}/complete",
        headers=emp1_a_h,
        files={"proof_file": ("meal1.png", PNG_MAGIC, "image/png")},
    )
    assert m1.status_code == 200
    assert m1.json()["earned_tier"] == "SILVER"
    proof_file_id = m1.json()["proof_file_id"]

    m2 = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day4_id}/complete",
        headers=emp1_a_h,
        files={"proof_file": ("meal2.png", PNG_MAGIC, "image/png")},
    )
    assert m2.json()["earned_tier"] == "GOLD"

    m3 = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day4_id}/complete",
        headers=emp1_a_h,
        files={"proof_file": ("meal3.png", PNG_MAGIC, "image/png")},
    )
    assert m3.json()["earned_tier"] == "DIAMOND"
    assert m3.json()["points_awarded"] == 30

    # Day 6 Plank: 2 min -> GOLD
    day6_id = tasks_by_day[6]["id"]
    p2 = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day6_id}/complete",
        headers=emp1_a_h,
        data={"proof_value": "2"},
    )
    assert p2.status_code == 200
    assert p2.json()["earned_tier"] == "GOLD"

    # Day 8 Gratitude: <3 rejected, 3 items accepted
    day8_id = tasks_by_day[8]["id"]
    bad_j = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day8_id}/complete",
        headers=emp1_a_h,
        data={"proof_text": json.dumps(["One", "Two"])},
    )
    assert bad_j.status_code == 400
    ok_j = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day8_id}/complete",
        headers=emp1_a_h,
        data={"proof_text": json.dumps(["Family", "Health", "Team"])},
    )
    assert ok_j.status_code == 200
    assert ok_j.json()["earned_tier"] == "SILVER"

    # Day 13 Fasting: 16h -> DIAMOND
    day13_id = tasks_by_day[13]["id"]
    f16 = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day13_id}/complete",
        headers=emp1_a_h,
        data={"proof_value": "16"},
    )
    assert f16.status_code == 200
    assert f16.json()["earned_tier"] == "DIAMOND"

    # Day 14 Positive Impact: tag emp2 + appreciation note -> notifies emp2
    day14_id = tasks_by_day[14]["id"]
    d14 = client.post(
        f"/api/v1/challenges/{ch_id}/tasks/{day14_id}/complete",
        headers=emp1_a_h,
        data={"tagged_employee_id": emp2_a_id, "proof_text": "Great teamwork this sprint!"},
    )
    assert d14.status_code == 200
    emp2_notifs = client.get("/api/v1/notifications", headers=emp2_a_h).json()["items"]
    assert any("Appreciation Note" in n["title"] for n in emp2_notifs)

    # Leaderboard reflects emp1 at rank 1
    after_detail = client.get(f"/api/v1/challenges/{ch_id}", headers=emp1_a_h).json()
    assert after_detail["ranking"][0]["employee_id"] == str(seeded_tenants["A"]["emp1"].id)
    assert after_detail["ranking"][0]["total_points"] == 105

    # Company A employee can download own company's proof image; Company B is blocked (404)
    assert client.get(f"/api/v1/challenges/proofs/{proof_file_id}", headers=emp2_a_h).status_code == 200
    emp1_b_h, _ = login_headers(client, "emp1@vertexlogistics.com")
    assert client.get(f"/api/v1/challenges/proofs/{proof_file_id}", headers=emp1_b_h).status_code == 404


def test_award_engine_idempotency_custom_tiers_and_isolation(client, seeded_tenants):
    hr_a_h, _ = login_headers(client, "hr@apexhealth.com")
    emp1_a_h, _ = login_headers(client, "emp1@apexhealth.com")
    admin_b_h, _ = login_headers(client, "admin@vertexlogistics.com")
    hr_b_h, _ = login_headers(client, "hr@vertexlogistics.com")

    # Setup Silver, Gold, Diamond + custom PLATINUM tier in Company A
    t_silver = client.post("/api/v1/awards/tiers", headers=hr_a_h, json={"code": "SILVER", "name": "Silver Coin", "rank_order": 1, "min_points_required": 10}).json()
    t_gold = client.post("/api/v1/awards/tiers", headers=hr_a_h, json={"code": "GOLD", "name": "Gold Coin", "rank_order": 2, "min_points_required": 50}).json()
    client.post("/api/v1/awards/tiers", headers=hr_a_h, json={"code": "PLATINUM", "name": "Platinum Custom", "rank_order": 4, "min_points_required": 500})

    # Setup goal + automatic Silver award rule
    client.post("/api/v1/wellness/goals", headers=hr_a_h, json={"scope": "COMPANY", "metric_type": "STEPS", "title": "Steps", "target_value": 6000, "unit": "steps"})
    client.post(
        "/api/v1/awards/rules",
        headers=hr_a_h,
        json={
            "tier_id": t_silver["id"],
            "name": "Daily 6k Steps Award",
            "trigger_source": "WELLNESS_GOAL",
            "evaluation_period": "DAILY",
            "threshold_config": {"metric_type": "STEPS", "min_ratio": 1.0},
            "points_value": 25,
            "reward_benefit_text": "Wellness Point Credit",
        },
    )

    # Logging 6,500 steps automatically triggers Silver award once
    log_res = client.post(
        "/api/v1/wellness/entries",
        headers=emp1_a_h,
        json={"metric_type": "STEPS", "value": 6500, "unit": "steps", "data_source": "MANUAL"},
    )
    assert log_res.status_code == 201
    assert len(log_res.json()["newly_granted_awards"]) == 1

    # Re-running batch evaluation MUST NOT create a duplicate grant or duplicate points!
    eval1 = client.post("/api/v1/awards/evaluate", headers=hr_a_h).json()
    assert eval1["newly_granted_count"] == 0

    grants_view = client.get("/api/v1/awards/grants", headers=emp1_a_h).json()
    assert grants_view["grants"]["total"] == 1
    assert grants_view["my_points"] == 25
    assert grants_view["current_tier"]["code"] == "SILVER"
    assert grants_view["next_tier"]["code"] == "GOLD"

    # Manual department grant creates grants for all Company A ENG employees
    man = client.post(
        "/api/v1/awards/grants",
        headers=hr_a_h,
        json={
            "tier_id": t_gold["id"],
            "target_scope": "DEPARTMENT",
            "department_id": str(seeded_tenants["A"]["department"].id),
            "points_awarded": 50,
            "reward_benefit_snapshot": "Team Lunch",
            "reason": "Sprint wellness champions",
        },
    )
    assert man.status_code == 201
    assert man.json()["granted_count"] == 5

    # Cross-tenant isolation: Company B cannot see Company A tiers, rules, grants, or wellness CSV
    assert len(client.get("/api/v1/awards/tiers", headers=admin_b_h).json()) == 0
    assert len(client.get("/api/v1/awards/rules", headers=admin_b_h).json()) == 0
    assert client.get("/api/v1/awards/grants", headers=admin_b_h).json()["grants"]["total"] == 0
    csv_b = client.get("/api/v1/reports/wellness?format=csv", headers=hr_b_h)
    assert csv_b.status_code == 200
    assert "6500" not in csv_b.text

    csv_a = client.get("/api/v1/reports/awards?format=csv", headers=hr_a_h)
    assert csv_a.status_code == 200
    assert "Sprint wellness champions" in csv_a.text
