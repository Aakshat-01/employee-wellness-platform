"""Automated tests for Attendance duplicate prevention, Leave policies/approvals/cancellation, and Permissions."""

from datetime import date, timedelta
from tests.conftest import login_headers


def test_attendance_checkin_checkout_duplicate_and_missing(client, seeded_tenants):
    emp1_h, _ = login_headers(client, "emp1@apexhealth.com")
    hr_h, _ = login_headers(client, "hr@apexhealth.com")

    # Check-out before check-in fails
    early_out = client.post("/api/v1/attendance/check-out", headers=emp1_h)
    assert early_out.status_code == 400
    assert early_out.json()["error"]["code"] == "NO_ACTIVE_CHECK_IN"

    # First check-in succeeds
    ci1 = client.post("/api/v1/attendance/check-in", headers=emp1_h, json={"notes": "Morning arrival"})
    assert ci1.status_code == 201
    assert ci1.json()["status"] == "PRESENT"

    # Second check-in same day blocked by DB unique constraint uq_attendance_employee_day -> 409
    ci2 = client.post("/api/v1/attendance/check-in", headers=emp1_h)
    assert ci2.status_code == 409
    assert ci2.json()["error"]["code"] == "DUPLICATE_CHECK_IN"

    # Check-out calculates working_minutes
    co1 = client.post("/api/v1/attendance/check-out", headers=emp1_h)
    assert co1.status_code == 200
    assert co1.json()["check_out_at"] is not None
    assert co1.json()["working_minutes"] >= 0

    # Second check-out fails
    co2 = client.post("/api/v1/attendance/check-out", headers=emp1_h)
    assert co2.status_code == 409

    # Missing attendance view for today shows employees who have NOT checked in (excludes emp1)
    today_str = date.today().isoformat()
    missing = client.get(f"/api/v1/attendance?missing_for_date={today_str}", headers=hr_h)
    assert missing.status_code == 200
    missing_emails = {row["email"] for row in missing.json()["items"]}
    assert "emp1@apexhealth.com" not in missing_emails
    assert "emp2@apexhealth.com" in missing_emails


def test_leave_apply_overlap_approval_self_block_and_cancel(client, seeded_tenants):
    emp1_h, _ = login_headers(client, "emp1@apexhealth.com")
    mgr_h, _ = login_headers(client, "manager@apexhealth.com")
    hr_h, _ = login_headers(client, "hr@apexhealth.com")
    emp2_h, _ = login_headers(client, "emp2@apexhealth.com")

    lt_id = str(seeded_tenants["A"]["leave_type"].id)
    start_d = (date.today() + timedelta(days=10)).isoformat()
    end_d = (date.today() + timedelta(days=12)).isoformat()

    # Apply leave (3 days)
    lr1 = client.post(
        "/api/v1/leaves/requests",
        headers=emp1_h,
        json={"leave_type_id": lt_id, "start_date": start_d, "end_date": end_d, "reason": "Vacation"},
    )
    assert lr1.status_code == 201
    lr1_id = lr1.json()["id"]

    # Overlapping leave rejected
    overlap = client.post(
        "/api/v1/leaves/requests",
        headers=emp1_h,
        json={"leave_type_id": lt_id, "start_date": start_d, "end_date": end_d, "reason": "Dup"},
    )
    assert overlap.status_code == 409
    assert overlap.json()["error"]["code"] == "OVERLAPPING_LEAVE"

    # Self-approval blocked even for Manager applying for own leave
    mgr_lr = client.post(
        "/api/v1/leaves/requests",
        headers=mgr_h,
        json={"leave_type_id": lt_id, "start_date": start_d, "end_date": start_d, "reason": "Personal"},
    )
    assert mgr_lr.status_code == 201
    self_dec = client.post(
        f"/api/v1/leaves/requests/{mgr_lr.json()['id']}/decision",
        headers=mgr_h,
        json={"action": "APPROVE"},
    )
    assert self_dec.status_code == 403
    assert self_dec.json()["error"]["code"] == "SELF_APPROVAL_FORBIDDEN"

    # Manager cannot approve non-direct report emp2
    emp2_lr = client.post(
        "/api/v1/leaves/requests",
        headers=emp2_h,
        json={"leave_type_id": lt_id, "start_date": start_d, "end_date": start_d, "reason": "Errand"},
    )
    assert emp2_lr.status_code == 201
    non_dr = client.post(
        f"/api/v1/leaves/requests/{emp2_lr.json()['id']}/decision",
        headers=mgr_h,
        json={"action": "APPROVE"},
    )
    assert non_dr.status_code == 403

    # Manager approves direct report emp1 -> deducts 3 days from balance & creates notification
    app_res = client.post(
        f"/api/v1/leaves/requests/{lr1_id}/decision",
        headers=mgr_h,
        json={"action": "APPROVE", "review_note": "Approved"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "APPROVED"

    bals = client.get("/api/v1/leaves/balances", headers=emp1_h).json()
    assert float(bals[0]["used_days"]) == 3.0
    assert float(bals[0]["remaining_days"]) == 12.0

    notifs = client.get("/api/v1/notifications", headers=emp1_h).json()["items"]
    assert any(n["category"] == "LEAVE" for n in notifs)

    # Employee cancels future unstarted approved leave -> restores balance to 0 used
    cancel = client.post(f"/api/v1/leaves/requests/{lr1_id}/cancel", headers=emp1_h)
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"
    bals_after = client.get("/api/v1/leaves/balances", headers=emp1_h).json()
    assert float(bals_after[0]["used_days"]) == 0.0

    # HR can reject emp2's request
    rej = client.post(
        f"/api/v1/leaves/requests/{emp2_lr.json()['id']}/decision",
        headers=hr_h,
        json={"action": "REJECT", "review_note": "Team coverage needed"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"


def test_permission_requests_and_hr_approval(client, seeded_tenants):
    emp1_h, _ = login_headers(client, "emp1@apexhealth.com")
    hr_h, _ = login_headers(client, "hr@apexhealth.com")

    # Invalid time window rejected
    bad = client.post(
        "/api/v1/permissions/requests",
        headers=emp1_h,
        json={
            "request_type": "LATE_ARRIVAL",
            "request_date": date.today().isoformat(),
            "start_time": "11:00:00",
            "end_time": "10:00:00",
            "reason": "Invalid",
        },
    )
    assert bad.status_code == 400

    # Valid permission request
    pr = client.post(
        "/api/v1/permissions/requests",
        headers=emp1_h,
        json={
            "request_type": "LATE_ARRIVAL",
            "request_date": date.today().isoformat(),
            "start_time": "09:00:00",
            "end_time": "10:15:00",
            "reason": "Clinic visit",
        },
    )
    assert pr.status_code == 201
    assert pr.json()["duration_minutes"] == 75
    pr_id = pr.json()["id"]

    dec = client.post(
        f"/api/v1/permissions/requests/{pr_id}/decision",
        headers=hr_h,
        json={"action": "APPROVE", "review_note": "Noted"},
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "APPROVED"
    assert dec.json()["reviewed_by"] is not None
