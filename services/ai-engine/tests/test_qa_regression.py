import os
from pathlib import Path
import sys
import uuid

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_PATH = SERVICE_ROOT / "test_qa_regression.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

import cv2  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
import numpy as np  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
import pytest  # noqa: E402

from app.core.database import engine  # noqa: E402
from app.core.seed_data import WEEK_IDS  # noqa: E402
from app.main import app  # noqa: E402
from app.utils.pdf_gen import (  # noqa: E402
    YaumiyahStudentSheetData,
    YaumiyahWeekSheetData,
    generate_yaumiyah_pdf,
)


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


def test_corrupt_omr_image_fails_gracefully_without_hang(client: TestClient) -> None:
    mentor_token, _ = _login(client, "salman@sekolahalampurwakarta.sch.id")
    headers = {"Authorization": f"Bearer {mentor_token}"}
    week_id = str(WEEK_IDS[0])

    resp = client.post(
        "/api/v1/jobs/omr",
        headers=headers,
        data={"student_id": "33333333-3333-4333-8333-333333333301", "week_id": week_id},
        files={"file": ("corrupt.jpg", b"not-a-valid-image-payload", "image/jpeg")},
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]

    job = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
    assert job.status_code == 200
    assert job.json()["status"] == "failed"
    assert job.json()["error_message"]


def test_valid_omr_populates_layout_version_and_mode(client: TestClient) -> None:
    mentor_token, _ = _login(client, "salman@sekolahalampurwakarta.sch.id")
    headers = {"Authorization": f"Bearer {mentor_token}"}
    week_id = str(WEEK_IDS[0])
    student_id = "33333333-3333-4333-8333-333333333301"

    pdf_bytes = generate_yaumiyah_pdf(
        YaumiyahStudentSheetData(
            student_id=student_id,
            student_name="Muhammad Farhan Pratama",
            nis="SAP-2026-501",
            group_name="Kelompok Saung Pinus - Kelas 5 SD",
            grade_level="SD-5",
        ),
        YaumiyahWeekSheetData(
            week_id=week_id,
            academic_year="2026/2027-Ganjil",
            week_number=1,
            date_range_label="20 Jul - 26 Jul 2026",
        ),
    )
    doc = pdfium.PdfDocument(pdf_bytes)
    pil_img = doc[0].render(scale=1240.0 / doc[0].get_width()).to_pil().convert("RGB")
    doc.close()
    bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    _, enc = cv2.imencode(".jpg", bgr)

    resp = client.post(
        "/api/v1/jobs/omr",
        headers=headers,
        data={"student_id": student_id, "week_id": week_id},
        files={"file": ("valid.jpg", enc.tobytes(), "image/jpeg")},
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]
    job_data = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
    assert job_data["status"] == "needs_review"
    assert job_data["result"]["layout_version"] == "v1"
    assert job_data["result"]["mode"] in {"cv_mobilenetv3_v1", "cv_opencv_fallback_v1"}


def test_nlp_empty_payload_and_verify_guards(client: TestClient) -> None:
    mentor_token, _ = _login(client, "salman@sekolahalampurwakarta.sch.id")
    headers = {"Authorization": f"Bearer {mentor_token}"}
    week_id = str(WEEK_IDS[0])

    # Empty text & no audio -> 400
    empty_resp = client.post(
        "/api/v1/jobs/nlp",
        headers=headers,
        data={"week_id": week_id},
    )
    assert empty_resp.status_code == 400

    # Valid text report to get a session_id
    ok_resp = client.post(
        "/api/v1/jobs/nlp",
        headers=headers,
        data={"week_id": week_id, "raw_text": "Semua siswa hadir dan sangat paham."},
    )
    assert ok_resp.status_code == 202, ok_resp.text
    session_id = ok_resp.json()["reference_id"]

    # Duplicate student_id in verify-progress -> 400
    dup_verify = client.post(
        f"/api/v1/sessions/{session_id}/verify-progress",
        headers=headers,
        json={
            "transcript_text": "test",
            "students": [
                {
                    "student_id": "33333333-3333-4333-8333-333333333301",
                    "attendance": "hadir",
                    "comprehension_score": 4,
                    "attitude_notes": "Baik",
                    "sentiment": "positif",
                },
                {
                    "student_id": "33333333-3333-4333-8333-333333333301",
                    "attendance": "hadir",
                    "comprehension_score": 5,
                    "attitude_notes": "Duplikat",
                    "sentiment": "positif",
                },
            ],
        },
    )
    assert dup_verify.status_code == 400


def test_cross_tenant_job_and_inactive_institution_blocked(client: TestClient) -> None:
    master_token, _ = _login(client, "master@mentoring.id")
    m_headers = {"Authorization": f"Bearer {master_token}"}

    # Create a second school
    inst_resp = client.post(
        "/api/v1/master/institutions",
        headers=m_headers,
        json={"code": "QA-SCH2", "name": "Sekolah Uji QA", "type": "sma", "city": "Bandung"},
    )
    assert inst_resp.status_code == 201, inst_resp.text
    inst2_id = inst_resp.json()["id"]

    adm_resp = client.post(
        "/api/v1/master/admins",
        headers=m_headers,
        json={
            "institution_id": inst2_id,
            "full_name": "Admin QA 2",
            "email": "admin2@qa.sch.id",
            "password": "password123",
        },
    )
    assert adm_resp.status_code == 201, adm_resp.text

    adm2_token, _ = _login(client, "admin2@qa.sch.id")
    adm2_headers = {"Authorization": f"Bearer {adm2_token}"}

    # Create an NLP job inside SAP-PWK
    sap_token, _ = _login(client, "admin@sekolahalampurwakarta.sch.id")
    sap_headers = {"Authorization": f"Bearer {sap_token}"}
    sap_job_resp = client.post(
        "/api/v1/jobs/nlp",
        headers=sap_headers,
        data={"week_id": str(WEEK_IDS[0]), "raw_text": "Semua siswa hadir."},
    )
    assert sap_job_resp.status_code == 202
    sap_job_id = sap_job_resp.json()["job_id"]

    # Admin 2 CANNOT inspect SAP-PWK job
    cross_job = client.get(f"/api/v1/jobs/{sap_job_id}", headers=adm2_headers)
    assert cross_job.status_code == 403

    # Deactivating school 2 blocks BOTH existing JWT and fresh login
    off_resp = client.patch(
        f"/api/v1/master/institutions/{inst2_id}",
        headers=m_headers,
        json={"is_active": False},
    )
    assert off_resp.status_code == 200
    assert client.get("/api/v1/admin/weeks", headers=adm2_headers).status_code == 403
    login_blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "admin2@qa.sch.id", "password": "password123"},
    )
    assert login_blocked.status_code == 403

    # Re-enable for clean state
    client.patch(
        f"/api/v1/master/institutions/{inst2_id}",
        headers=m_headers,
        json={"is_active": True},
    )

    # Admin validation checks: invalid week dates (422), duplicate week (409), non-PDF material (400)
    bad_week = client.post(
        "/api/v1/admin/weeks",
        headers=sap_headers,
        json={
            "academic_year": "2026/2027-Ganjil",
            "week_number": 10,
            "start_date": "2026-09-20",
            "end_date": "2026-09-10",
        },
    )
    assert bad_week.status_code == 422

    dup_week = client.post(
        "/api/v1/admin/weeks",
        headers=sap_headers,
        json={
            "academic_year": "2026/2027-Ganjil",
            "week_number": 1,
            "start_date": "2026-07-20",
            "end_date": "2026-07-26",
        },
    )
    assert dup_week.status_code == 409

    bad_pdf = client.post(
        "/api/v1/admin/materials/upload",
        headers=sap_headers,
        data={
            "week_id": str(WEEK_IDS[0]),
            "grade_level": "SD-5",
            "title": "Materi Uji",
            "key_objectives": "Menguji penolakan berkas non-PDF.",
        },
        files={"file": ("fake.txt", b"hello", "text/plain")},
    )
    assert bad_pdf.status_code == 400

    # Cross-institution student in verify-progress -> 403
    grp2 = client.post(
        "/api/v1/admin/groups",
        headers=adm2_headers,
        json={"name": "Kelompok QA 2", "grade_level": "SMA-10", "academic_year": "2026/2027-Ganjil"},
    ).json()
    st2 = client.post(
        "/api/v1/admin/students",
        headers=adm2_headers,
        json={"nis": f"QA-{uuid.uuid4().hex[:6]}", "full_name": "Siswa QA Dua", "group_id": grp2["id"]},
    ).json()
    sap_session_id = sap_job_resp.json()["reference_id"]
    cross_verify = client.post(
        f"/api/v1/sessions/{sap_session_id}/verify-progress",
        headers=sap_headers,
        json={
            "transcript_text": "test",
            "students": [
                {
                    "student_id": st2["id"],
                    "attendance": "hadir",
                    "comprehension_score": 4,
                    "attitude_notes": "Cross",
                    "sentiment": "positif",
                }
            ],
        },
    )
    assert cross_verify.status_code == 403
