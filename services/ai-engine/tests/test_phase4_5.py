from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
import sys
import uuid

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_PATH = SERVICE_ROOT / "test_phase4_5.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.seed_data import (
    ADMIN_ID,
    DEFAULT_INSTITUTION_ID,
    GROUP_SD5_ID,
    GROUP_SMP7_ID,
    WEEK_IDS,
)  # noqa: E402
from app.main import app  # noqa: E402
from app.models.dw_orm import DimStudent, FactWeeklyMentoring  # noqa: E402
from app.models.orm import (  # noqa: E402
    AcademicWeek,
    MentoringSession,
    Student,
    StudentWeeklyProgress,
    WeeklyMaterial,
    YaumiyahDetail,
    YaumiyahItem,
    YaumiyahSubmission,
)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


def _seed_six_weeks_verified_data() -> list[uuid.UUID]:
    """Seed weeks 5 & 6 plus verified Yaumiyah & NLP progress across all 6 weeks for 10 students."""
    with SessionLocal() as db:
        week5_id = uuid.UUID("44444444-4444-4444-8444-444444444405")
        week6_id = uuid.UUID("44444444-4444-4444-8444-444444444406")
        extra_weeks = [
            AcademicWeek(
                id=week5_id,
                institution_id=DEFAULT_INSTITUTION_ID,
                academic_year="2026/2027-Ganjil",
                week_number=5,
                start_date=date(2026, 8, 17),
                end_date=date(2026, 8, 23),
            ),
            AcademicWeek(
                id=week6_id,
                institution_id=DEFAULT_INSTITUTION_ID,
                academic_year="2026/2027-Ganjil",
                week_number=6,
                start_date=date(2026, 8, 24),
                end_date=date(2026, 8, 30),
            ),
        ]
        for w in extra_weeks:
            if db.scalar(select(AcademicWeek).where(AcademicWeek.id == w.id)) is None:
                db.add(w)
        db.flush()

        all_weeks = db.scalars(select(AcademicWeek).order_by(AcademicWeek.week_number.asc())).all()
        students = db.scalars(select(Student).order_by(Student.nis.asc())).all()
        items = db.scalars(select(YaumiyahItem).order_by(YaumiyahItem.sort_order.asc())).all()

        now = datetime.now(timezone.utc)
        for wk_idx, wk in enumerate(all_weeks):
            for st_idx, st in enumerate(students):
                # Create varied trajectories: some high, some declining (at risk!)
                is_declining = st_idx in (2, 7)
                target_done_ratio = (
                    max(0.28, 0.85 - 0.11 * wk_idx)
                    if is_declining
                    else min(0.95, 0.72 + 0.04 * wk_idx)
                )

                sub = db.scalar(
                    select(YaumiyahSubmission).where(
                        YaumiyahSubmission.student_id == st.id,
                        YaumiyahSubmission.week_id == wk.id,
                    )
                )
                if sub is None:
                    sub = YaumiyahSubmission(
                        student_id=st.id,
                        week_id=wk.id,
                        uploaded_by=ADMIN_ID,
                        image_url=f"/storage/omr/seed_{st.nis}_w{wk.week_number}.jpg",
                        status="verified",
                        verified_at=now,
                    )
                    db.add(sub)
                    db.flush()

                    cell_counter = 0
                    for item in items:
                        for day in range(1, 8):
                            is_done = ((cell_counter % 10) / 10.0) < target_done_ratio
                            status_val = "done" if is_done else "missed"
                            db.add(
                                YaumiyahDetail(
                                    submission_id=sub.id,
                                    item_id=item.id,
                                    day_of_week=day,
                                    ai_status=status_val,
                                    ai_confidence=0.95,
                                    final_status=status_val,
                                )
                            )
                            cell_counter += 1

                prog = db.scalar(
                    select(StudentWeeklyProgress).where(
                        StudentWeeklyProgress.student_id == st.id,
                        StudentWeeklyProgress.week_id == wk.id,
                    )
                )
                if prog is None:
                    db.add(
                        StudentWeeklyProgress(
                            student_id=st.id,
                            week_id=wk.id,
                            attendance="hadir" if not (is_declining and wk_idx == 5) else "izin",
                            comprehension_score=2 if is_declining and wk_idx >= 4 else 4,
                            attitude_notes=(
                                "Perlu pendampingan tambahan terkait kedisiplinan amalan."
                                if is_declining
                                else "Aktif dan konsisten menyimak materi."
                            ),
                            sentiment="butuh_perhatian" if is_declining else "positif",
                            ambiguous_entity=False,
                            status="verified",
                            verified_at=now,
                        )
                    )

            # Ensure mentoring session record exists for mentor attendance KPI
            for gid in (GROUP_SD5_ID, GROUP_SMP7_ID):
                if db.scalar(
                    select(MentoringSession).where(
                        MentoringSession.group_id == gid,
                        MentoringSession.week_id == wk.id,
                    )
                ) is None:
                    db.add(
                        MentoringSession(
                            group_id=gid,
                            week_id=wk.id,
                            mentor_id=ADMIN_ID,
                            session_date=datetime.combine(wk.start_date, datetime.min.time(), tzinfo=timezone.utc)
                            + timedelta(days=4),
                            location_note="Saung Utama",
                            mentor_present=True,
                            report_status="verified",
                        )
                    )

        # Ensure material exists for week 5 & 6 too
        if db.scalar(select(WeeklyMaterial).where(WeeklyMaterial.week_id == week5_id)) is None:
            db.add(
                WeeklyMaterial(
                    institution_id=DEFAULT_INSTITUTION_ID,
                    week_id=week5_id,
                    grade_level="SD-5",
                    title="Menjaga Amanah & Kejujuran",
                    key_objectives="Siswa jujur dalam mengisi lembar mutabaah yaumiyah.",
                    uploaded_by=ADMIN_ID,
                )
            )
        db.commit()
        return [s.id for s in students]


def test_etl_scd2_dl_predict_and_analytics_endpoints(client: TestClient) -> None:
    student_ids = _seed_six_weeks_verified_data()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@sekolahalampurwakarta.sch.id", "password": "password123"},
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    # 1. Run ETL sync-dw
    etl_resp = client.post("/api/v1/etl/sync-dw", headers=headers)
    assert etl_resp.status_code == 200, etl_resp.text
    etl_data = etl_resp.json()["synced"]
    assert etl_data["dim_weeks"] >= 6
    assert etl_data["facts_upserted"] >= 60  # at least 10 students x 6 weeks

    # 2. Test SCD Type 2 by moving student[0] from SD-5 to SMP-7 and re-syncing
    with SessionLocal() as db:
        moved = db.scalar(select(Student).where(Student.id == student_ids[0]))
        assert moved is not None
        moved.group_id = GROUP_SMP7_ID
        db.commit()

    etl_resp2 = client.post("/api/v1/etl/sync-dw", headers=headers)
    assert etl_resp2.status_code == 200
    assert etl_resp2.json()["synced"]["dim_students_scd2_versioned"] == 1

    with SessionLocal() as db:
        versions = db.scalars(
            select(DimStudent).where(DimStudent.student_id == student_ids[0])
        ).all()
        assert len(versions) == 2
        assert sum(1 for v in versions if v.is_current) == 1
        assert sum(1 for v in versions if not v.is_current and v.effective_to is not None) == 1

    # 3. Trigger async Multi-Task GRU forecast (202 Accepted)
    dl_resp = client.post("/api/v1/jobs/dl-predict", headers=headers)
    assert dl_resp.status_code == 202, dl_resp.text
    job_id = dl_resp.json()["job_id"]

    job_status = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
    assert job_status.status_code == 200
    assert job_status.json()["status"] == "verified"
    assert job_status.json()["result"]["students_predicted"] == 10

    with SessionLocal() as db:
        facts_with_pred = db.scalars(
            select(FactWeeklyMentoring).where(
                FactWeeklyMentoring.predicted_next_week_pct.is_not(None),
                FactWeeklyMentoring.risk_category.is_not(None),
            )
        ).all()
        assert len(facts_with_pred) == 10

    # 4. Verify all /api/v1/analytics/* endpoints return HTTP 200 with valid structure
    ov = client.get("/api/v1/analytics/overview", headers=headers)
    assert ov.status_code == 200, ov.text
    ov_json = ov.json()
    assert ov_json["selected_week"]["week_number"] == 6
    assert ov_json["kpis"]["avg_yaumiyah_pct"] > 0
    assert "early_warning" in ov_json

    qd = client.get("/api/v1/analytics/quadrant", headers=headers)
    assert qd.status_code == 200, qd.text
    assert len(qd.json()["points"]) == 10
    assert all(
        pt["quadrant"] in {"Teladan", "Teoretis", "Praktisi", "Prioritas Intervensi"}
        for pt in qd.json()["points"]
    )

    tr = client.get("/api/v1/analytics/trends", headers=headers)
    assert tr.status_code == 200, tr.text
    assert len(tr.json()["weekly_trends"]) == 6
    assert len(tr.json()["category_breakdown"]) == 4

    stu = client.get(f"/api/v1/analytics/students/{student_ids[2]}", headers=headers)
    assert stu.status_code == 200, stu.text
    stu_json = stu.json()
    assert len(stu_json["history"]) == 6
    assert stu_json["forecast"]["predicted_next_week_pct"] is not None
    assert stu_json["forecast"]["risk_category"] in {"Stabil", "Waspada", "Risiko Penurunan"}
    assert len(stu_json["forecast"]["attention_weights"]) == 6
