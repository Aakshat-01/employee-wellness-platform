"""Pytest fixtures strictly targeting PostgreSQL TEST_DATABASE_URL (never SQLite)."""

from collections.abc import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models import (
    Company,
    CompanyStatus,
    Department,
    Designation,
    LeaveBalance,
    LeaveType,
    SubscriptionPlan,
    User,
    UserRole,
)
from app.security import hash_password

if not settings.TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL is required in backend/.env for automated tests")
if not settings.TEST_DATABASE_URL.startswith("postgresql"):
    raise RuntimeError("TEST_DATABASE_URL must be a PostgreSQL connection string")

connect_args = {"prepare_threshold": None} if "+psycopg" in settings.TEST_DATABASE_URL else {}
test_engine = create_engine(settings.TEST_DATABASE_URL, pool_pre_ping=True, pool_recycle=300, connect_args=connect_args)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
def setup_test_schema():
    """Recreate clean schema on TEST_DATABASE_URL before the test suite runs."""
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Truncate all tables cleanly between tests for deterministic PostgreSQL state."""
    with test_engine.begin() as conn:
        table_names = [t.name for t in reversed(Base.metadata.sorted_tables)]
        if table_names:
            conn.execute(text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE"))
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_tenants(db_session: Session) -> dict:
    """Create Super Admin and two completely isolated companies with full role hierarchy."""
    plan = SubscriptionPlan(
        code="GROWTH",
        name="Growth Plan",
        max_employees=50,
        default_features={"attendance": True, "leave": True, "permissions": True, "wellness": True},
    )
    db_session.add(plan)
    db_session.flush()

    super_admin = User(
        company_id=None,
        email="superadmin@platform-admin.com",
        password_hash=hash_password("SuperPass123!"),
        full_name="Platform Super Admin",
        role=UserRole.SUPER_ADMIN,
    )
    db_session.add(super_admin)

    def _build_company(name: str, slug: str, domain: str):
        comp = Company(
            name=name,
            slug=slug,
            plan_id=plan.id,
            status=CompanyStatus.ACTIVE,
            timezone="UTC",
            feature_flags=dict(plan.default_features),
        )
        db_session.add(comp)
        db_session.flush()

        dept = Department(company_id=comp.id, name="Engineering", code="ENG")
        desig = Designation(company_id=comp.id, title="Software Engineer")
        db_session.add_all([dept, desig])
        db_session.flush()

        admin = User(
            company_id=comp.id,
            email=f"admin@{domain}",
            password_hash=hash_password("Pass1234!"),
            full_name=f"{name} Admin",
            role=UserRole.COMPANY_ADMIN,
            employee_code="ADM1",
            department_id=dept.id,
            designation_id=desig.id,
        )
        hr = User(
            company_id=comp.id,
            email=f"hr@{domain}",
            password_hash=hash_password("Pass1234!"),
            full_name=f"{name} HR",
            role=UserRole.HR,
            employee_code="HR1",
            department_id=dept.id,
            designation_id=desig.id,
        )
        mgr = User(
            company_id=comp.id,
            email=f"manager@{domain}",
            password_hash=hash_password("Pass1234!"),
            full_name=f"{name} Manager",
            role=UserRole.MANAGER,
            employee_code="MGR1",
            department_id=dept.id,
            designation_id=desig.id,
        )
        db_session.add_all([admin, hr, mgr])
        db_session.flush()

        emp1 = User(
            company_id=comp.id,
            email=f"emp1@{domain}",
            password_hash=hash_password("Pass1234!"),
            full_name=f"{name} Emp1",
            role=UserRole.EMPLOYEE,
            employee_code="EMP1",
            department_id=dept.id,
            designation_id=desig.id,
            manager_id=mgr.id,
        )
        emp2 = User(
            company_id=comp.id,
            email=f"emp2@{domain}",
            password_hash=hash_password("Pass1234!"),
            full_name=f"{name} Emp2",
            role=UserRole.EMPLOYEE,
            employee_code="EMP2",
            department_id=dept.id,
            designation_id=desig.id,
            manager_id=None,  # Not reporting to mgr
        )
        db_session.add_all([emp1, emp2])
        db_session.flush()

        lt = LeaveType(company_id=comp.id, code="ANNUAL", name="Annual Leave", annual_quota_days=15)
        db_session.add(lt)
        db_session.flush()

        from datetime import date

        year = date.today().year
        for u in [admin, hr, mgr, emp1, emp2]:
            db_session.add(
                LeaveBalance(
                    company_id=comp.id,
                    employee_id=u.id,
                    leave_type_id=lt.id,
                    year=year,
                    allocated_days=15,
                    used_days=0,
                )
            )
        return {
            "company": comp,
            "department": dept,
            "designation": desig,
            "leave_type": lt,
            "admin": admin,
            "hr": hr,
            "manager": mgr,
            "emp1": emp1,
            "emp2": emp2,
        }

    comp_a = _build_company("Apex Health", "apex-health", "apexhealth.com")
    comp_b = _build_company("Vertex Logistics", "vertex-logistics", "vertexlogistics.com")
    db_session.commit()
    return {"plan": plan, "super_admin": super_admin, "A": comp_a, "B": comp_b}


def login_headers(client: TestClient, email: str, password: str = "Pass1234!") -> tuple[dict, dict]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data
