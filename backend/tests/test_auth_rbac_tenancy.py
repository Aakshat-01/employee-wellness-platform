"""Automated tests for Auth, Refresh Rotation, RBAC across 5 roles, and Strict Tenant Isolation."""

from datetime import datetime, timedelta, timezone
import jwt

from app.config import settings
from tests.conftest import login_headers


def test_auth_login_refresh_rotation_reuse_and_logout(client, seeded_tenants):
    # Invalid password rejected
    bad = client.post("/api/v1/auth/login", json={"email": "emp1@apexhealth.com", "password": "wrong"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Valid login + /me
    headers, tokens = login_headers(client, "emp1@apexhealth.com")
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["company_name"] == "Apex Health"

    # Refresh rotation issues new pair
    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r1.status_code == 200
    new_tokens = r1.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # Reusing already-rotated refresh token triggers family revocation
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    # Subsequent refresh with the newer token from the compromised family is also rejected
    after_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert after_reuse.status_code == 401

    # Fresh login + explicit logout revokes refresh token
    headers2, tokens2 = login_headers(client, "emp1@apexhealth.com")
    lo = client.post("/api/v1/auth/logout", headers=headers2, json={"refresh_token": tokens2["refresh_token"]})
    assert lo.status_code == 204
    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens2["refresh_token"]})
    assert after_logout.status_code == 401


def test_super_admin_isolation_and_company_suspension(client, seeded_tenants):
    sa_headers, _ = login_headers(client, "superadmin@platform-admin.com", "SuperPass123!")
    admin_a_headers, _ = login_headers(client, "admin@apexhealth.com")

    # Super Admin can list & onboard companies, but CANNOT access tenant routes
    dash = client.get("/api/v1/platform/dashboard", headers=sa_headers)
    assert dash.status_code == 200
    assert dash.json()["total_companies"] == 2

    sa_on_tenant = client.get("/api/v1/employees", headers=sa_headers)
    assert sa_on_tenant.status_code == 403
    assert sa_on_tenant.json()["error"]["code"] == "TENANT_ONLY_ROUTE"

    # Company Admin CANNOT access /platform/*
    admin_on_platform = client.get("/api/v1/platform/companies", headers=admin_a_headers)
    assert admin_on_platform.status_code == 403
    assert admin_on_platform.json()["error"]["code"] == "SUPER_ADMIN_REQUIRED"

    # Super Admin onboard new company
    onboard = client.post(
        "/api/v1/platform/companies",
        headers=sa_headers,
        json={
            "name": "Horizon Care",
            "slug": "horizon-care",
            "plan_id": str(seeded_tenants["plan"].id),
            "timezone": "UTC",
            "admin_email": "admin@horizoncare.com",
            "admin_full_name": "Horizon Admin",
            "admin_password": "HorizonPass123!",
        },
    )
    assert onboard.status_code == 201
    new_comp_id = onboard.json()["id"]

    # Newly onboarded admin can sign in
    hor_headers, _ = login_headers(client, "admin@horizoncare.com", "HorizonPass123!")
    assert client.get("/api/v1/employees", headers=hor_headers).status_code == 200

    # Suspending Company immediately blocks active token AND login
    susp = client.patch(
        f"/api/v1/platform/companies/{new_comp_id}",
        headers=sa_headers,
        json={"status": "SUSPENDED"},
    )
    assert susp.status_code == 200
    assert client.get("/api/v1/employees", headers=hor_headers).status_code == 403
    blocked_login = client.post("/api/v1/auth/login", json={"email": "admin@horizoncare.com", "password": "HorizonPass123!"})
    assert blocked_login.status_code == 403


def test_strict_cross_tenant_isolation(client, seeded_tenants):
    admin_a_headers, _ = login_headers(client, "admin@apexhealth.com")
    hr_b_headers, _ = login_headers(client, "hr@vertexlogistics.com")
    emp_b_id = seeded_tenants["B"]["emp1"].id
    dept_b_id = seeded_tenants["B"]["department"].id
    mgr_b_id = seeded_tenants["B"]["manager"].id

    # Admin A sees ONLY Company A employees (5 users), never Company B
    list_a = client.get("/api/v1/employees", headers=admin_a_headers)
    assert list_a.status_code == 200
    emails_a = {u["email"] for u in list_a.json()["items"]}
    assert all(e.endswith("@apexhealth.com") for e in emails_a)
    assert "emp1@vertexlogistics.com" not in emails_a

    # Admin A attempting to read or patch Company B employee gets 404 (not found in tenant)
    assert client.get(f"/api/v1/employees/{emp_b_id}", headers=admin_a_headers).status_code == 404
    assert (
        client.patch(f"/api/v1/employees/{emp_b_id}", headers=admin_a_headers, json={"full_name": "Hacked"}).status_code
        == 404
    )

    # Admin A attempting to attach Company B department or manager fails
    cross_fk = client.post(
        "/api/v1/employees",
        headers=admin_a_headers,
        json={
            "email": "new@apexhealth.com",
            "full_name": "New Hire",
            "password": "Password123!",
            "department_id": str(dept_b_id),
            "manager_id": str(mgr_b_id),
        },
    )
    assert cross_fk.status_code == 400
    assert cross_fk.json()["error"]["code"] == "INVALID_TENANT_REFERENCE"

    # Cross-tenant leave/permission decision attempt fails with 404
    emp_b_headers, _ = login_headers(client, "emp1@vertexlogistics.com")
    lr_b = client.post(
        "/api/v1/leaves/requests",
        headers=emp_b_headers,
        json={
            "leave_type_id": str(seeded_tenants["B"]["leave_type"].id),
            "start_date": "2027-01-10",
            "end_date": "2027-01-11",
            "reason": "Trip",
        },
    )
    assert lr_b.status_code == 201
    lr_b_id = lr_b.json()["id"]

    assert (
        client.post(
            f"/api/v1/leaves/requests/{lr_b_id}/decision",
            headers=admin_a_headers,
            json={"action": "APPROVE"},
        ).status_code
        == 404
    )
    # Tampered JWT claiming Company B for Company A user is rejected
    forged_token = jwt.encode(
        {
            "sub": str(seeded_tenants["A"]["admin"].id),
            "role": "COMPANY_ADMIN",
            "company_id": str(seeded_tenants["B"]["company"].id),
            "token_type": "access",
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    tampered = client.get("/api/v1/employees", headers={"Authorization": f"Bearer {forged_token}"})
    assert tampered.status_code == 403
    assert tampered.json()["error"]["code"] == "TENANT_MISMATCH"
    assert hr_b_headers  # keep fixture active


def test_rbac_matrix_all_roles(client, seeded_tenants):
    admin_h, _ = login_headers(client, "admin@apexhealth.com")
    hr_h, _ = login_headers(client, "hr@apexhealth.com")
    mgr_h, _ = login_headers(client, "manager@apexhealth.com")
    emp1_h, _ = login_headers(client, "emp1@apexhealth.com")

    emp2_id = seeded_tenants["A"]["emp2"].id

    # Employee restrictions
    assert client.post("/api/v1/departments", headers=emp1_h, json={"name": "Sales", "code": "SLS"}).status_code == 403
    assert client.post("/api/v1/leaves/policies", headers=emp1_h, json={"code": "PAT", "name": "Paternity", "annual_quota_days": 5}).status_code == 403
    assert client.get(f"/api/v1/employees/{emp2_id}", headers=emp1_h).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=emp1_h).status_code == 403

    # Manager: sees direct report emp1, blocked from non-direct report emp2, cannot create employees or view audit logs
    assert client.get(f"/api/v1/employees/{seeded_tenants['A']['emp1'].id}", headers=mgr_h).status_code == 200
    assert client.get(f"/api/v1/employees/{emp2_id}", headers=mgr_h).status_code == 403
    assert client.post("/api/v1/employees", headers=mgr_h, json={"email": "x@apexhealth.com", "full_name": "X", "password": "Password1!"}).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=mgr_h).status_code == 403

    # HR: can create EMPLOYEE, cannot create COMPANY_ADMIN, cannot view Company Admin audit logs
    ok_emp = client.post(
        "/api/v1/employees",
        headers=hr_h,
        json={"email": "newhire@apexhealth.com", "full_name": "New Hire", "password": "Password1!", "role": "EMPLOYEE"},
    )
    assert ok_emp.status_code == 201
    bad_admin = client.post(
        "/api/v1/employees",
        headers=hr_h,
        json={"email": "adm2@apexhealth.com", "full_name": "Adm 2", "password": "Password1!", "role": "COMPANY_ADMIN"},
    )
    assert bad_admin.status_code == 403
    assert client.get("/api/v1/audit-logs", headers=hr_h).status_code == 403

    # Company Admin: can view company audit logs
    aud = client.get("/api/v1/audit-logs", headers=admin_h)
    assert aud.status_code == 200
    assert aud.json()["total"] >= 1
