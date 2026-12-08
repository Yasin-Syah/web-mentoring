import io
import os
from pathlib import Path
import sys

# Ensure isolated test SQLite DB and correct import path before importing app
SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_PATH = SERVICE_ROOT / "test_phase1.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
import numpy as np  # noqa: E402
import cv2  # noqa: E402
from pypdf import PdfReader  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
import pytest  # noqa: E402

from app.core.database import engine  # noqa: E402
from app.core.seed_data import (  # noqa: E402
    GROUP_SD5_ID,
    WEEK_IDS,
)
from app.cv_omr.grid_mapper import get_cell_boxes_px  # noqa: E402
from app.main import app  # noqa: E402
from app.utils.pdf_gen import (  # noqa: E402
    YaumiyahStudentSheetData,
    YaumiyahWeekSheetData,
    generate_yaumiyah_pdf,
)

STUDENT_FARHAN_ID = "33333333-3333-4333-8333-333333333301"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


def _login(client: TestClient, email: str, password: str = "password123") -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "access_token" in data
    return data["access_token"]


def test_auth_and_rbac(client: TestClient) -> None:
    admin_token = _login(client, "admin@sekolahalampurwakarta.sch.id")
    mentor_token = _login(client, "salman@sekolahalampurwakarta.sch.id")

    # Mentor cannot access admin-only materials endpoint
    forbidden = client.get(
        "/api/v1/admin/materials",
        headers={"Authorization": f"Bearer {mentor_token}"},
    )
    assert forbidden.status_code == 403

    # Admin can access admin materials
    allowed = client.get(
        "/api/v1/admin/materials",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert allowed.status_code == 200
    assert len(allowed.json()) == 4


def test_pdf_template_generation_and_grid_mapper(client: TestClient) -> None:
    boxes = get_cell_boxes_px()
    assert len(boxes) == 70  # 10 items x 7 days

    mentor_token = _login(client, "salman@sekolahalampurwakarta.sch.id")
    week_id = str(WEEK_IDS[0])

    # Single student PDF
    resp = client.get(
        f"/api/v1/templates/yaumiyah/{STUDENT_FARHAN_ID}/{week_id}/pdf",
        headers={"Authorization": f"Bearer {mentor_token}"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/pdf")
    assert resp.content.startswith(b"%PDF")

    reader = PdfReader(io.BytesIO(resp.content))
    assert len(reader.pages) == 1

    # Save generated sample PDF into storage/ for manual inspection
    sample_out = SERVICE_ROOT / "storage" / "test_yaumiyah_sample.pdf"
    sample_out.parent.mkdir(parents=True, exist_ok=True)
    sample_out.write_bytes(resp.content)

    # Bulk group PDF (5 students in SD-5)
    admin_token = _login(client, "admin@sekolahalampurwakarta.sch.id")
    bulk_resp = client.get(
        f"/api/v1/templates/yaumiyah/group/{GROUP_SD5_ID}/{week_id}/pdf",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert bulk_resp.status_code == 200
    bulk_reader = PdfReader(io.BytesIO(bulk_resp.content))
    assert len(bulk_reader.pages) == 5


def test_async_omr_job_202_and_verification_log(client: TestClient) -> None:
    mentor_token = _login(client, "salman@sekolahalampurwakarta.sch.id")
    week_id = str(WEEK_IDS[0])

    # Render a valid Yaumiyah PDF page to JPEG for the real CV OMR pipeline
    pdf_bytes = generate_yaumiyah_pdf(
        YaumiyahStudentSheetData(
            student_id=STUDENT_FARHAN_ID,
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
        headers={"Authorization": f"Bearer {mentor_token}"},
        data={"student_id": STUDENT_FARHAN_ID, "week_id": week_id},
        files={"file": ("scan_farhan.jpg", enc.tobytes(), "image/jpeg")},
    )
    assert resp.status_code == 202, resp.text
    accepted = resp.json()
    assert accepted["status"] == "queued"
    job_id = accepted["job_id"]
    submission_id = accepted["reference_id"]

    # TestClient runs BackgroundTasks synchronously before returning response
    job_resp = client.get(
        f"/api/v1/jobs/{job_id}",
        headers={"Authorization": f"Bearer {mentor_token}"},
    )
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "needs_review"
    cells = job_data["result"]["cells"]
    assert len(cells) == 70

    # Mentor verifies grid (logged into ai_evaluation_logs)
    verify_resp = client.post(
        f"/api/v1/jobs/omr/{submission_id}/verify",
        headers={"Authorization": f"Bearer {mentor_token}"},
        json={
            "cells": [
                {"item_code": c["item_code"], "day_index": c["day_index"], "final_status": "done"}
                for c in cells
            ]
        },
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["status"] == "verified"
    assert verify_resp.json()["logged_evaluation_id"]


def test_async_nlp_job_202_and_verification_log(client: TestClient) -> None:
    mentor_token = _login(client, "salman@sekolahalampurwakarta.sch.id")
    week_id = str(WEEK_IDS[0])

    resp = client.post(
        "/api/v1/jobs/nlp",
        headers={"Authorization": f"Bearer {mentor_token}"},
        data={
            "week_id": week_id,
            "group_id": str(GROUP_SD5_ID),
            "raw_text": "Alhamdulillah Farhan dan Zayd aktif mengikuti kajian adab shalat.",
        },
    )
    assert resp.status_code == 202, resp.text
    accepted = resp.json()
    assert accepted["status"] == "queued"
    job_id = accepted["job_id"]
    session_id = accepted["reference_id"]

    job_resp = client.get(
        f"/api/v1/jobs/{job_id}",
        headers={"Authorization": f"Bearer {mentor_token}"},
    )
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "needs_review"
    students = job_data["result"]["students"]
    assert len(students) == 5

    verify_resp = client.post(
        f"/api/v1/jobs/nlp/{session_id}/verify",
        headers={"Authorization": f"Bearer {mentor_token}"},
        json={
            "students": [
                {
                    "student_id": s["student_id"],
                    "attendance": "hadir",
                    "comprehension_score": 5,
                    "attitude_notes": "Aktif dan tertib.",
                    "sentiment": "positif",
                }
                for s in students
            ]
        },
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["status"] == "verified"
    assert verify_resp.json()["logged_evaluation_id"]
