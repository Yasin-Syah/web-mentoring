import os
from pathlib import Path
import sys
import uuid

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_PATH = SERVICE_ROOT / "test_mutabaah_web.db"
if "DATABASE_URL" not in os.environ:
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, select  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.core.seed_data import DEFAULT_INSTITUTION_ID, GROUP_SD5_ID, WEEK_IDS, init_dev_sqlite_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.dw_orm import DimStudent, DimWeek, FactWeeklyMentoring  # noqa: E402
from app.models.orm import (  # noqa: E402
    AiEvaluationLog,
    Institution,
    Student,
    User,
    YaumiyahDetail,
    YaumiyahSubmission,
)
from app.pipelines.bi_etl import sync_dw  # noqa: E402


def _login(client: TestClient, email: str, password: str = "password123") -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_mutabaah_mode_settings_student_daily_and_mentor_verify() -> None:
    init_dev_sqlite_db()

    # Ensure SAP institution starts in paper mode for a deterministic test
    with SessionLocal() as db:
        inst = db.scalar(select(Institution).where(Institution.id == DEFAULT_INSTITUTION_ID))
        assert inst is not None
        original_mode = inst.yaumiyah_mode
        inst.yaumiyah_mode = "paper"
        db.commit()

    created_student_id: uuid.UUID | None = None
    created_guardian_id: uuid.UUID | None = None
    created_submission_id: uuid.UUID | None = None

    try:
      with TestClient(app) as client:
        admin_hdrs = _login(client, "admin@sekolahalampurwakarta.sch.id")
        mentor_hdrs = _login(client, "salman@sekolahalampurwakarta.sch.id")

        # 1. Admin creates a unique student with a wali_siswa login account
        suffix = uuid.uuid4().hex[:6]
        student_email = f"wali.{suffix}@sekolahalampurwakarta.sch.id"
        create_res = client.post(
            "/api/v1/admin/students",
            headers=admin_hdrs,
            json={
                "nis": f"SAP-WEB-{suffix}",
                "full_name": f"Siswa Web {suffix}",
                "aliases": ["Webby"],
                "group_id": str(GROUP_SD5_ID),
                "is_active": True,
                "account_email": student_email,
                "account_password": "password123",
            },
        )
        assert create_res.status_code == 201, create_res.text
        student_data = create_res.json()
        student_id = student_data["id"]
        created_student_id = uuid.UUID(student_id)
        if student_data.get("guardian_user_id"):
            created_guardian_id = uuid.UUID(student_data["guardian_user_id"])
        assert student_data["guardian_email"] == student_email

        wali_hdrs = _login(client, student_email, "password123")
        week_id = str(WEEK_IDS[0])

        # 2. Public accounts includes wali_siswa role
        pub_res = client.get("/api/v1/auth/accounts")
        assert pub_res.status_code == 200
        assert any(a["email"] == student_email and a["role"] == "wali_siswa" for a in pub_res.json())

        # 3. Default mode 'paper' blocks web mutabaah writes with 403
        blocked_student = client.put(
            "/api/v1/mutabaah/my/daily",
            headers=wali_hdrs,
            json={
                "student_id": student_id,
                "week_id": week_id,
                "day_index": 1,
                "items": [{"item_code": "SUBUH", "status": "done"}],
            },
        )
        assert blocked_student.status_code == 403

        blocked_mentor = client.put(
            "/api/v1/mentor/mutabaah/daily",
            headers=mentor_hdrs,
            json={
                "student_id": student_id,
                "week_id": week_id,
                "cells": [{"item_code": "SUBUH", "day_index": 1, "final_status": "done"}],
                "auto_verify": True,
            },
        )
        assert blocked_mentor.status_code == 403

        # 4. wali_siswa cannot access /admin/settings
        assert client.get("/api/v1/admin/settings", headers=wali_hdrs).status_code == 403
        assert (
            client.patch(
                "/api/v1/admin/settings",
                headers=wali_hdrs,
                json={"yaumiyah_mode": "web_daily"},
            ).status_code
            == 403
        )

        # 5. Admin rejects invalid yaumiyah_mode (422) and updates paper -> web_daily -> hybrid
        bad_mode = client.patch(
            "/api/v1/admin/settings",
            headers=admin_hdrs,
            json={"yaumiyah_mode": "magic_mode"},
        )
        assert bad_mode.status_code == 422

        set_web = client.patch(
            "/api/v1/admin/settings",
            headers=admin_hdrs,
            json={"yaumiyah_mode": "web_daily"},
        )
        assert set_web.status_code == 200, set_web.text
        assert set_web.json()["yaumiyah_mode"] == "web_daily"

        get_settings = client.get("/api/v1/admin/settings", headers=admin_hdrs)
        assert get_settings.status_code == 200
        assert get_settings.json()["yaumiyah_mode"] == "web_daily"

        # 6. wali_siswa fetches GET /api/v1/mutabaah/my
        my_res = client.get(f"/api/v1/mutabaah/my?week_id={week_id}", headers=wali_hdrs)
        assert my_res.status_code == 200, my_res.text
        my_body = my_res.json()
        assert my_body["institution"]["yaumiyah_mode"] == "web_daily"
        assert my_body["selected_student_id"] == student_id
        assert len(my_body["items"]) == 10
        assert len(my_body["days"]) == 7
        assert len(my_body["cells"]) == 70

        # 7. wali_siswa cannot edit another student (403)
        other_student_id = "33333333-3333-4333-8333-333333333302"
        other_res = client.put(
            "/api/v1/mutabaah/my/daily",
            headers=wali_hdrs,
            json={
                "student_id": other_student_id,
                "week_id": week_id,
                "day_index": 1,
                "items": [{"item_code": "SUBUH", "status": "done"}],
            },
        )
        assert other_res.status_code == 403

        # 8. wali_siswa submits day 1 (7 done) and day 2 (7 done) -> status needs_review
        all_codes = [it["code"] for it in my_body["items"]]
        day1_items = [
            {"item_code": code, "status": "done" if idx < 7 else "missed"}
            for idx, code in enumerate(all_codes)
        ]
        save_d1 = client.put(
            "/api/v1/mutabaah/my/daily",
            headers=wali_hdrs,
            json={
                "student_id": student_id,
                "week_id": week_id,
                "day_index": 1,
                "items": day1_items,
            },
        )
        assert save_d1.status_code == 200, save_d1.text
        assert save_d1.json()["status"] == "needs_review"
        assert save_d1.json()["done_count"] == 7

        save_d2 = client.put(
            "/api/v1/mutabaah/my/daily",
            headers=wali_hdrs,
            json={
                "student_id": student_id,
                "week_id": week_id,
                "day_index": 2,
                "items": day1_items,
            },
        )
        assert save_d2.status_code == 200, save_d2.text
        assert save_d2.json()["status"] == "needs_review"
        submission_id = uuid.UUID(save_d2.json()["submission_id"])
        created_submission_id = submission_id

        # 9. Admin switches to hybrid; mentor sees yaumiyah_mode='hybrid' and needs_review submission
        set_hybrid = client.patch(
            "/api/v1/admin/settings",
            headers=admin_hdrs,
            json={"yaumiyah_mode": "hybrid"},
        )
        assert set_hybrid.status_code == 200
        assert set_hybrid.json()["yaumiyah_mode"] == "hybrid"

        sess_res = client.get(f"/api/v1/mentor/sessions/{week_id}", headers=mentor_hdrs)
        assert sess_res.status_code == 200, sess_res.text
        sess_body = sess_res.json()
        assert sess_body["yaumiyah_mode"] == "hybrid"
        matched_sub = next((s for s in sess_body["submissions"] if s["student_id"] == student_id), None)
        assert matched_sub is not None
        assert matched_sub["status"] == "needs_review"

        # 10. Mentor verifies via PUT /api/v1/mentor/mutabaah/daily (auto_verify=True)
        # Keep 14 done total out of 70 => 20.0%
        mentor_cells = [
            {"item_code": c["item_code"], "day_index": c["day_index"], "final_status": "done" if c["day_index"] in (1, 2) and all_codes.index(c["item_code"]) < 7 else "missed"}
            for c in my_body["cells"]
        ]
        ver_res = client.put(
            "/api/v1/mentor/mutabaah/daily",
            headers=mentor_hdrs,
            json={
                "student_id": student_id,
                "week_id": week_id,
                "cells": mentor_cells,
                "auto_verify": True,
            },
        )
        assert ver_res.status_code == 200, ver_res.text
        assert ver_res.json()["status"] == "verified"

      # 11. Verify DB state, AiEvaluationLog, and BI DW sync
      with SessionLocal() as db:
        sub = db.scalar(select(YaumiyahSubmission).where(YaumiyahSubmission.id == submission_id))
        assert sub is not None and sub.status == "verified"

        eval_log = db.scalar(
            select(AiEvaluationLog).where(
                AiEvaluationLog.module == "web_daily",
                AiEvaluationLog.reference_id == submission_id,
            )
        )
        assert eval_log is not None

        sync_dw(db)
        fact = db.scalar(
            select(FactWeeklyMentoring)
            .join(DimStudent, FactWeeklyMentoring.student_sk == DimStudent.student_sk)
            .join(DimWeek, FactWeeklyMentoring.week_sk == DimWeek.week_sk)
            .where(
                DimStudent.student_id == uuid.UUID(student_id),
                DimWeek.week_id == WEEK_IDS[0],
            )
        )
        assert fact is not None
        assert fact.yaumiyah_completion_pct == 20.0
    finally:
        with SessionLocal() as db:
            if created_student_id is not None:
                dim_sks = db.scalars(
                    select(DimStudent.student_sk).where(DimStudent.student_id == created_student_id)
                ).all()
                if dim_sks:
                    db.execute(delete(FactWeeklyMentoring).where(FactWeeklyMentoring.student_sk.in_(dim_sks)))
                    db.execute(delete(DimStudent).where(DimStudent.student_sk.in_(dim_sks)))
            if created_submission_id is not None:
                db.execute(
                    delete(AiEvaluationLog).where(
                        AiEvaluationLog.module == "web_daily",
                        AiEvaluationLog.reference_id == created_submission_id,
                    )
                )
                db.execute(delete(YaumiyahDetail).where(YaumiyahDetail.submission_id == created_submission_id))
                db.execute(delete(YaumiyahSubmission).where(YaumiyahSubmission.id == created_submission_id))
            if created_student_id is not None:
                db.execute(delete(Student).where(Student.id == created_student_id))
            if created_guardian_id is not None:
                db.execute(delete(User).where(User.id == created_guardian_id))
            inst = db.scalar(select(Institution).where(Institution.id == DEFAULT_INSTITUTION_ID))
            if inst is not None:
                inst.yaumiyah_mode = original_mode
            db.commit()
