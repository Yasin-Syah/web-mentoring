import math
import os
from pathlib import Path
import sys
import uuid

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_PATH = SERVICE_ROOT / "test_phase2.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

import cv2  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
import numpy as np  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.seed_data import WEEK_IDS  # noqa: E402
from app.models.orm import AiEvaluationLog  # noqa: E402
from app.main import app  # noqa: E402
from app.pipelines.cv_omr.grid_mapper import get_cell_boxes_px  # noqa: E402
from app.pipelines.cv_omr.pipeline import run_omr_pipeline  # noqa: E402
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


def _render_tilted_shadowed_sheet(student_id: str, week_id: str, out_path: Path) -> Path:
    pdf_bytes = generate_yaumiyah_pdf(
        student=YaumiyahStudentSheetData(
            student_id=student_id,
            student_name="Muhammad Farhan Pratama",
            nis="SAP-2026-501",
            group_name="Kelompok Saung Pinus - Kelas 5 SD",
            grade_level="SD-5",
        ),
        week=YaumiyahWeekSheetData(
            week_id=week_id,
            academic_year="2026/2027-Ganjil",
            week_number=1,
            date_range_label="20 Jul - 26 Jul 2026",
        ),
    )

    doc = pdfium.PdfDocument(pdf_bytes)
    page = doc[0]
    bitmap = page.render(scale=1240.0 / page.get_width())
    pil_img = bitmap.to_pil().convert("RGB")
    doc.close()

    img_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    img_bgr = cv2.resize(img_bgr, (1240, 1754), interpolation=cv2.INTER_AREA)

    # Draw synthetic checkmarks on the first row (SUBUH) for Sen, Sel, Rab
    boxes = get_cell_boxes_px()
    for box in boxes:
        if box.row_index == 0 and box.col_index in (0, 1, 2):
            cx = (box.x1 + box.x2) // 2
            cy = (box.y1 + box.y2) // 2
            cv2.line(img_bgr, (cx - 14, cy + 2), (cx - 3, cy + 12), (25, 25, 25), 3, cv2.LINE_AA)
            cv2.line(img_bgr, (cx - 3, cy + 12), (cx + 16, cy - 12), (25, 25, 25), 3, cv2.LINE_AA)

    # Pad white margin around page before applying 15-degree perspective tilt
    pad = 180
    padded = cv2.copyMakeBorder(img_bgr, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(240, 240, 240))
    ph, pw = padded.shape[:2]

    # 15-degree rotation + slight perspective keystone tilt
    center = (pw / 2.0, ph / 2.0)
    rot_m = cv2.getRotationMatrix2D(center, 15.0, 0.90)
    rotated = cv2.warpAffine(padded, rot_m, (pw, ph), borderValue=(235, 235, 235))

    src = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])
    dst = np.float32(
        [
            [pw * 0.04, ph * 0.02],
            [pw * 0.96, ph * 0.05],
            [pw * 0.99, ph * 0.97],
            [pw * 0.01, ph * 0.95],
        ]
    )
    persp_m = cv2.getPerspectiveTransform(src, dst)
    tilted = cv2.warpPerspective(rotated, persp_m, (pw, ph), borderValue=(230, 230, 230))

    # Diagonal outdoor shadow gradient
    x = np.linspace(-1.0, 1.0, pw, dtype=np.float32)
    y = np.linspace(-1.0, 1.0, ph, dtype=np.float32)
    xx, yy = np.meshgrid(x, y)
    grad = xx * math.cos(math.pi / 4.0) + yy * math.sin(math.pi / 4.0)
    mask = np.clip((grad + 1.0) / 2.0, 0.0, 1.0)
    shadow = 0.58 + 0.42 * mask
    shadowed = np.clip(tilted.astype(np.float32) * shadow[:, :, np.newaxis], 0, 255).astype(np.uint8)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), shadowed, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    return out_path


def test_end_to_end_pdf_15deg_shadow_omr_pipeline() -> None:
    week_id = str(WEEK_IDS[0])
    img_path = _render_tilted_shadowed_sheet(
        STUDENT_FARHAN_ID,
        week_id,
        SERVICE_ROOT / "storage" / "test_tilted_15deg_shadow.jpg",
    )

    result = run_omr_pipeline(str(img_path))
    warped_img = cv2.imread(result["warped_image_path"], cv2.IMREAD_COLOR)
    assert warped_img is not None
    assert warped_img.shape == (1754, 1240, 3)

    assert result["qr_payload"] is not None
    assert result["qr_payload"]["student_id"] == STUDENT_FARHAN_ID
    assert result["qr_payload"]["week_id"] == week_id
    assert result["qr_payload"]["layout_version"] == "v1"

    assert len(result["cells"]) == 70
    assert result["latency_ms"] > 0

    # Check that the 3 marked cells on row 0 (SUBUH) were recognized as done
    first_row = {c["day_index"]: c for c in result["cells"] if c["item_code"] == "SUBUH"}
    assert first_row[1]["ai_status"] == "done"
    assert first_row[2]["ai_status"] == "done"
    assert first_row[3]["ai_status"] == "done"


def test_api_async_omr_job_and_yaumiyah_verify_endpoint(client: TestClient) -> None:
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "salman@sekolahalampurwakarta.sch.id", "password": "password123"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    week_id = str(WEEK_IDS[0])
    img_path = _render_tilted_shadowed_sheet(
        STUDENT_FARHAN_ID,
        week_id,
        SERVICE_ROOT / "storage" / "test_api_tilted_sheet.jpg",
    )

    with img_path.open("rb") as f:
        resp = client.post(
            "/api/v1/jobs/omr",
            headers={"Authorization": f"Bearer {token}"},
            data={"student_id": STUDENT_FARHAN_ID, "week_id": week_id},
            files={"file": ("tilted_scan.jpg", f.read(), "image/jpeg")},
        )
    assert resp.status_code == 202, resp.text
    accepted = resp.json()
    job_id = accepted["job_id"]
    submission_id = accepted["reference_id"]

    job_resp = client.get(f"/api/v1/jobs/{job_id}", headers={"Authorization": f"Bearer {token}"})
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "needs_review", job_data
    assert job_data["result"]["warped_image_url"].startswith("/storage/warped/")
    assert len(job_data["result"]["cells"]) == 70

    verify_resp = client.post(
        f"/api/v1/yaumiyah/{submission_id}/verify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "cells": [
                {
                    "item_code": c["item_code"],
                    "day_index": c["day_index"],
                    "final_status": "done" if c["day_index"] <= 3 else "missed",
                }
                for c in job_data["result"]["cells"]
            ]
        },
    )
    assert verify_resp.status_code == 200, verify_resp.text
    assert verify_resp.json()["status"] == "verified"

    with SessionLocal() as db:
        eval_log = db.scalar(
            select(AiEvaluationLog).where(
                AiEvaluationLog.module == "cv_omr",
                AiEvaluationLog.reference_id == uuid.UUID(submission_id),
            )
        )
        assert eval_log is not None
        assert eval_log.raw_ai_output
        assert eval_log.human_verified_output
