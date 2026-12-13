import os
from pathlib import Path
import sys

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_PATH = SERVICE_ROOT / "test_multi_institution.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402

from app.core.database import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


def _login(client: TestClient, email: str, password: str = "password123") -> tuple[str, dict]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return data["access_token"], data["user"]


def test_master_admin_and_strict_multi_tenant_isolation(client: TestClient) -> None:
    # 1. Master Admin login
    master_token, master_user = _login(client, "master@mentoring.id")
    assert master_user["role"] == "master_admin"
    master_headers = {"Authorization": f"Bearer {master_token}"}

    # 2. Overview should include default Sekolah Alam Purwakarta
    ov_resp = client.get("/api/v1/master/overview", headers=master_headers)
    assert ov_resp.status_code == 200, ov_resp.text
    ov = ov_resp.json()
    assert ov["total_institutions"] >= 1
    assert any(inst["code"] == "SAP-PWK" for inst in ov["institutions"])

    # 3. Create a Campus institution ("ITB-SALMAN")
    campus_resp = client.post(
        "/api/v1/master/institutions",
        headers=master_headers,
        json={
            "code": "itb salman",
            "name": "LDK Salman ITB",
            "type": "kampus",
            "city": "Bandung",
            "academic_year": "2026/2027-Ganjil",
        },
    )
    assert campus_resp.status_code == 201, campus_resp.text
    campus = campus_resp.json()
    campus_id = campus["id"]
    assert campus["code"] == "ITB-SALMAN"
    assert campus["type"] == "kampus"

    # Duplicate code -> 409
    dup_campus = client.post(
        "/api/v1/master/institutions",
        headers=master_headers,
        json={
            "code": "ITB-SALMAN",
            "name": "Duplikat",
            "type": "kampus",
        },
    )
    assert dup_campus.status_code == 409

    # 4. Create Campus Admin account
    campus_admin_resp = client.post(
        "/api/v1/master/admins",
        headers=master_headers,
        json={
            "institution_id": campus_id,
            "full_name": "Pengurus Salman ITB",
            "email": "admin@salman.itb.ac.id",
            "password": "password123",
        },
    )
    assert campus_admin_resp.status_code == 201, campus_admin_resp.text

    # 5. Campus Admin logs in and creates mentor, group, student (with SAME NIS as SAP!), material, week
    c_token, c_user = _login(client, "admin@salman.itb.ac.id")
    assert c_user["institution_id"] == campus_id
    assert c_user["institution"]["type"] == "kampus"
    c_headers = {"Authorization": f"Bearer {c_token}"}

    # Auto-seeded 4 weeks for campus
    c_weeks = client.get("/api/v1/admin/weeks", headers=c_headers).json()
    assert len(c_weeks) == 4
    week_1_id = c_weeks[0]["id"]

    # Add Week 5 for campus
    w5_resp = client.post(
        "/api/v1/admin/weeks",
        headers=c_headers,
        json={
            "academic_year": "2026/2027-Ganjil",
            "week_number": 5,
            "start_date": "2026-08-17",
            "end_date": "2026-08-23",
        },
    )
    assert w5_resp.status_code == 201, w5_resp.text

    c_mentor = client.post(
        "/api/v1/admin/mentors",
        headers=c_headers,
        json={
            "full_name": "Kang Muslih",
            "email": "muslih@salman.itb.ac.id",
            "password": "password123",
        },
    )
    assert c_mentor.status_code == 201, c_mentor.text
    c_mentor_id = c_mentor.json()["id"]

    c_group = client.post(
        "/api/v1/admin/groups",
        headers=c_headers,
        json={
            "name": "Halaqah Al-Khawarizmi",
            "grade_level": "FT-2025",
            "academic_year": "2026/2027-Ganjil",
            "mentor_id": c_mentor_id,
        },
    )
    assert c_group.status_code == 201, c_group.text
    c_group_id = c_group.json()["id"]

    # Same NIS "SAP-2026-501" as Sekolah Alam student must succeed in Campus!
    c_student = client.post(
        "/api/v1/admin/students",
        headers=c_headers,
        json={
            "nis": "SAP-2026-501",
            "full_name": "Ahmad Mujahid",
            "aliases": ["Mujahid", "Jihad"],
            "group_id": c_group_id,
        },
    )
    assert c_student.status_code == 201, c_student.text
    c_student_id = c_student.json()["id"]

    # 6. Strict Tenant Isolation Verification
    # Campus admin trying to spoof X-Institution-Id to SAP is ignored!
    sap_inst_id = "00000000-0000-4000-8000-000000000001"
    c_students_spoofed = client.get(
        "/api/v1/admin/students",
        headers={**c_headers, "X-Institution-Id": sap_inst_id},
    )
    assert c_students_spoofed.status_code == 200
    assert len(c_students_spoofed.json()) == 1
    assert c_students_spoofed.json()[0]["id"] == c_student_id

    # SAP admin cannot see Campus students, groups, mentors, or weeks
    sap_token, _ = _login(client, "admin@sekolahalampurwakarta.sch.id")
    sap_headers = {"Authorization": f"Bearer {sap_token}"}
    sap_students = client.get("/api/v1/admin/students", headers=sap_headers).json()
    assert all(s["id"] != c_student_id for s in sap_students)
    sap_weeks = client.get("/api/v1/admin/weeks", headers=sap_headers).json()
    assert len(sap_weeks) == 4  # Campus's week 5 does NOT appear in SAP

    # 7. Master Admin switching context via X-Institution-Id sees Campus & downloads Campus PDF
    m_campus_students = client.get(
        "/api/v1/admin/students",
        headers={**master_headers, "X-Institution-Id": campus_id},
    )
    assert m_campus_students.status_code == 200
    assert len(m_campus_students.json()) == 1
    assert m_campus_students.json()[0]["full_name"] == "Ahmad Mujahid"

    pdf_resp = client.get(
        f"/api/v1/templates/yaumiyah/{c_student_id}/{week_1_id}/pdf",
        headers={**master_headers, "X-Institution-Id": campus_id},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # 8. Public accounts directory includes master_admin + both institutions
    accounts = client.get("/api/v1/auth/accounts").json()
    assert accounts[0]["role"] == "master_admin"
    assert any(a["email"] == "admin@salman.itb.ac.id" and a["institution_type"] == "kampus" for a in accounts)
    assert any(a["email"] == "muslih@salman.itb.ac.id" and a["institution_name"] == "LDK Salman ITB" for a in accounts)
