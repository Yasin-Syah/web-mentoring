import os
from pathlib import Path
import sys

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_PATH = SERVICE_ROOT / "test_admin_master.db"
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


def _login_admin(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@sekolahalampurwakarta.sch.id", "password": "password123"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_admin_master_crud_mentors_groups_students(client: TestClient) -> None:
    headers = _login_admin(client)

    # 1. Mentors CRUD + duplicate check + bcrypt login + deactivation
    create_mentor_resp = client.post(
        "/api/v1/admin/mentors",
        headers=headers,
        json={
            "full_name": "Ustadz Yusuf",
            "email": "Yusuf@SekolahAlamPurwakarta.sch.id ",
            "password": "secret123",
        },
    )
    assert create_mentor_resp.status_code == 201, create_mentor_resp.text
    mentor = create_mentor_resp.json()
    mentor_id = mentor["id"]
    assert mentor["email"] == "yusuf@sekolahalampurwakarta.sch.id"
    assert mentor["is_active"] is True

    dup_mentor_resp = client.post(
        "/api/v1/admin/mentors",
        headers=headers,
        json={
            "full_name": "Ustadz Yusuf Dua",
            "email": "yusuf@sekolahalampurwakarta.sch.id",
            "password": "secret123",
        },
    )
    assert dup_mentor_resp.status_code == 409

    mentor_login = client.post(
        "/api/v1/auth/login",
        json={"email": "yusuf@sekolahalampurwakarta.sch.id", "password": "secret123"},
    )
    assert mentor_login.status_code == 200, mentor_login.text

    update_mentor_resp = client.patch(
        f"/api/v1/admin/mentors/{mentor_id}",
        headers=headers,
        json={"password": "newpass456", "is_active": False},
    )
    assert update_mentor_resp.status_code == 200, update_mentor_resp.text
    assert update_mentor_resp.json()["is_active"] is False

    inactive_login = client.post(
        "/api/v1/auth/login",
        json={"email": "yusuf@sekolahalampurwakarta.sch.id", "password": "newpass456"},
    )
    assert inactive_login.status_code == 401

    reactivate_resp = client.patch(
        f"/api/v1/admin/mentors/{mentor_id}",
        headers=headers,
        json={"is_active": True},
    )
    assert reactivate_resp.status_code == 200
    relogin_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "yusuf@sekolahalampurwakarta.sch.id", "password": "newpass456"},
    )
    assert relogin_resp.status_code == 200

    # 2. Groups CRUD + protect non-empty delete + allow empty delete
    group_a_resp = client.post(
        "/api/v1/admin/groups",
        headers=headers,
        json={
            "name": "Kelompok Saung Jati - Kelas 6 SD",
            "grade_level": "SD-6",
            "academic_year": "2026/2027-Ganjil",
            "mentor_id": mentor_id,
        },
    )
    assert group_a_resp.status_code == 201, group_a_resp.text
    group_a = group_a_resp.json()
    group_a_id = group_a["id"]
    assert group_a["mentor_name"] == "Ustadz Yusuf"

    group_b_resp = client.post(
        "/api/v1/admin/groups",
        headers=headers,
        json={
            "name": "Kelompok Saung Merbau - Kelas 8 SMP",
            "grade_level": "SMP-8",
            "academic_year": "2026/2027-Ganjil",
        },
    )
    assert group_b_resp.status_code == 201, group_b_resp.text
    group_b_id = group_b_resp.json()["id"]

    edit_group_resp = client.patch(
        f"/api/v1/admin/groups/{group_a_id}",
        headers=headers,
        json={"name": "Kelompok Saung Jati - Kelas 6A"},
    )
    assert edit_group_resp.status_code == 200
    assert edit_group_resp.json()["name"] == "Kelompok Saung Jati - Kelas 6A"

    # 3. Students CRUD + alias cleanup + duplicate NIS + move group + deactivation
    student_resp = client.post(
        "/api/v1/admin/students",
        headers=headers,
        json={
            "nis": "SAP-2026-601",
            "full_name": "Ali Zainal Abidin",
            "aliases": ["  Ali ", "ali", ""],
            "group_id": group_a_id,
        },
    )
    assert student_resp.status_code == 201, student_resp.text
    student = student_resp.json()
    student_id = student["id"]
    assert student["aliases"] == ["Ali"]
    assert student["group_name"] == "Kelompok Saung Jati - Kelas 6A"

    dup_student_resp = client.post(
        "/api/v1/admin/students",
        headers=headers,
        json={
            "nis": "sap-2026-601",
            "full_name": "Duplikat NIS",
            "aliases": [],
            "group_id": group_a_id,
        },
    )
    assert dup_student_resp.status_code == 409

    # Reject deleting group_a while student is inside
    blocked_delete = client.delete(f"/api/v1/admin/groups/{group_a_id}", headers=headers)
    assert blocked_delete.status_code == 409

    # Move student to group_b and deactivate
    move_resp = client.patch(
        f"/api/v1/admin/students/{student_id}",
        headers=headers,
        json={"group_id": group_b_id, "is_active": False},
    )
    assert move_resp.status_code == 200, move_resp.text
    moved = move_resp.json()
    assert moved["group_id"] == group_b_id
    assert moved["is_active"] is False

    # Now group_a is empty -> delete succeeds
    ok_delete = client.delete(f"/api/v1/admin/groups/{group_a_id}", headers=headers)
    assert ok_delete.status_code == 200
    assert ok_delete.json()["deleted"] is True

    # Excluded from /admin/groups active students, included in /admin/students?include_inactive=true
    groups_after = client.get("/api/v1/admin/groups", headers=headers)
    assert groups_after.status_code == 200
    group_b_after = next(g for g in groups_after.json() if g["id"] == group_b_id)
    assert all(s["id"] != student_id for s in group_b_after["students"])

    students_all = client.get("/api/v1/admin/students?include_inactive=true", headers=headers)
    assert students_all.status_code == 200
    assert any(s["id"] == student_id and s["is_active"] is False for s in students_all.json())

    students_active_only = client.get("/api/v1/admin/students?include_inactive=false", headers=headers)
    assert students_active_only.status_code == 200
    assert all(s["id"] != student_id for s in students_active_only.json())


def test_public_accounts_reflects_updates_and_case_insensitive_login(client: TestClient) -> None:
    headers = _login_admin(client)

    accounts_before = client.get("/api/v1/auth/accounts")
    assert accounts_before.status_code == 200, accounts_before.text
    rows_before = accounts_before.json()
    assert rows_before[0]["role"] == "master_admin"
    assert any(
        r["role"] == "admin_sekolah" and r["group_label"] == "Admin Sekolah"
        for r in rows_before
    )

    # Case-insensitive login check for existing mentor created in previous test
    mixed_login = client.post(
        "/api/v1/auth/login",
        json={"email": "YUSUF@SekolahAlamPurwakarta.sch.id", "password": "newpass456"},
    )
    assert mixed_login.status_code == 200, mixed_login.text

    # Find Yusuf's mentor id, rename & deactivate, then check /accounts updates dynamically
    mentors = client.get("/api/v1/admin/mentors", headers=headers).json()
    yusuf = next(m for m in mentors if m["email"] == "yusuf@sekolahalampurwakarta.sch.id")

    rename_resp = client.patch(
        f"/api/v1/admin/mentors/{yusuf['id']}",
        headers=headers,
        json={"full_name": "Ustadz Yusuf Baru"},
    )
    assert rename_resp.status_code == 200

    accounts_renamed = client.get("/api/v1/auth/accounts").json()
    assert any(
        a["email"] == "yusuf@sekolahalampurwakarta.sch.id" and a["full_name"] == "Ustadz Yusuf Baru"
        for a in accounts_renamed
    )

    deactivate_resp = client.patch(
        f"/api/v1/admin/mentors/{yusuf['id']}",
        headers=headers,
        json={"is_active": False},
    )
    assert deactivate_resp.status_code == 200

    accounts_after_deactivate = client.get("/api/v1/auth/accounts").json()
    assert all(a["email"] != "yusuf@sekolahalampurwakarta.sch.id" for a in accounts_after_deactivate)


def test_seed_synthetic_demo_and_dl_forecast_analytics(client: TestClient) -> None:
    headers = _login_admin(client)

    seed_resp = client.post("/api/v1/admin/seed-synthetic-demo", headers=headers)
    assert seed_resp.status_code == 200, seed_resp.text
    seed_data = seed_resp.json()
    assert seed_data["weeks_count"] == 6
    assert seed_data["students_seeded"] == 10
    assert seed_data["details_seeded"] == 10 * 6 * 70

    # Trigger DL forecast and confirm job completes
    dl_resp = client.post("/api/v1/jobs/dl-predict", headers=headers)
    assert dl_resp.status_code == 202, dl_resp.text
    job_id = dl_resp.json()["job_id"]
    job_status = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
    assert job_status.status_code == 200
    assert job_status.json()["status"] == "verified"

    ov = client.get("/api/v1/analytics/overview", headers=headers).json()
    assert ov["selected_week"]["week_number"] == 6
    assert ov["kpis"]["avg_yaumiyah_pct"] > 0
    assert len(ov["early_warning"]) >= 2

    quad = client.get("/api/v1/analytics/quadrant", headers=headers).json()
    assert len(quad["points"]) == 10
    quadrants_seen = {pt["quadrant"] for pt in quad["points"]}
    assert quadrants_seen == {"Teladan", "Teoretis", "Praktisi", "Prioritas Intervensi"}

    trends = client.get("/api/v1/analytics/trends", headers=headers).json()
    assert len(trends["weekly_trends"]) == 6
    assert all(c["completion_pct"] > 0 for c in trends["category_breakdown"])

    risk_student_id = ov["early_warning"][0]["student_id"]
    st_detail = client.get(f"/api/v1/analytics/students/{risk_student_id}", headers=headers).json()
    assert len(st_detail["history"]) == 6
    assert st_detail["forecast"]["predicted_next_week_pct"] is not None
    assert len(st_detail["forecast"]["attention_weights"]) == 6
