from dataclasses import dataclass
import io
import json
from typing import Any, Sequence

import cv2
import numpy as np
from PIL import Image
import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.core.config import load_omr_layout


@dataclass(frozen=True)
class YaumiyahStudentSheetData:
    student_id: str
    student_name: str
    nis: str
    group_name: str
    grade_level: str
    institution_name: str = "Sekolah Alam Purwakarta"
    is_campus: bool = False


@dataclass(frozen=True)
class YaumiyahWeekSheetData:
    week_id: str
    academic_year: str
    week_number: int
    date_range_label: str


_ARUCO_DICT_MAP = {
    "DICT_4X4_50": cv2.aruco.DICT_4X4_50,
    "DICT_4X4_100": cv2.aruco.DICT_4X4_100,
    "DICT_5X5_50": cv2.aruco.DICT_5X5_50,
}


def _generate_aruco_image_reader(dictionary_name: str, marker_id: int, px_size: int = 240) -> ImageReader:
    dict_id = _ARUCO_DICT_MAP.get(dictionary_name, cv2.aruco.DICT_4X4_50)
    aruco_dict = cv2.aruco.getPredefinedDictionary(dict_id)
    marker_arr: np.ndarray = cv2.aruco.generateImageMarker(aruco_dict, marker_id, px_size)
    pil_img = Image.fromarray(marker_arr).convert("RGB")
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def _generate_qr_image_reader(payload: dict[str, Any]) -> ImageReader:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=1,
    )
    qr.add_data(json.dumps(payload, separators=(",", ":")))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def _draw_yaumiyah_page(
    c: canvas.Canvas,
    student: YaumiyahStudentSheetData,
    week: YaumiyahWeekSheetData,
    layout: dict[str, Any],
) -> None:
    page_cfg = layout["page"]
    page_w_mm = float(page_cfg["width_mm"])
    page_h_mm = float(page_cfg["height_mm"])

    def to_rl_y(top_mm: float, height_mm: float = 0.0) -> float:
        return (page_h_mm - top_mm - height_mm) * mm

    # 1. Draw 4 ArUco markers at exact coordinates from shared/omr_layout_v1.json
    aruco_cfg = layout["aruco"]
    dict_name = aruco_cfg["dictionary"]
    marker_size_mm = float(aruco_cfg["marker_size_mm"])
    for corner_cfg in aruco_cfg["corners"].values():
        marker_id = int(corner_cfg["id"])
        mx = float(corner_cfg["x_mm"])
        my = float(corner_cfg["y_mm"])
        marker_reader = _generate_aruco_image_reader(dict_name, marker_id)
        c.drawImage(
            marker_reader,
            mx * mm,
            to_rl_y(my, marker_size_mm),
            width=marker_size_mm * mm,
            height=marker_size_mm * mm,
            preserveAspectRatio=True,
        )

    # 2. Draw QR Code cleanly below top-right ArUco marker (184..198, 12..26 mm) and above grid (71.28 mm)
    qr_x_mm = 148.0
    qr_y_mm = 27.0
    qr_size_mm = 32.0
    qr_payload = {
        "student_id": student.student_id,
        "week_id": week.week_id,
        "layout_version": layout["layout_version"],
    }
    qr_reader = _generate_qr_image_reader(qr_payload)
    c.drawImage(
        qr_reader,
        qr_x_mm * mm,
        to_rl_y(qr_y_mm, qr_size_mm),
        width=qr_size_mm * mm,
        height=qr_size_mm * mm,
        preserveAspectRatio=True,
    )
    c.setFont("Helvetica", 6.5)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawCentredString((qr_x_mm + qr_size_mm / 2.0) * mm, to_rl_y(qr_y_mm + qr_size_mm + 2.5), "QR Verifikasi OMR")

    # 3. Header Section (strictly right of top-left ArUco 12..26 mm and left of QR 148 mm)
    header_x_mm = 29.0
    c.setFillColor(colors.HexColor("#065F46"))
    c.setFont("Helvetica-Bold", 12.5)
    c.drawString(header_x_mm * mm, to_rl_y(17.0), student.institution_name.upper()[:42])

    c.setFillColor(colors.HexColor("#0F172A"))
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(header_x_mm * mm, to_rl_y(23.0), "LEMBAR MUTABA'AH AMALAN YAUMIYAH")

    # Student metadata box
    meta_top_mm = 26.5
    meta_w_mm = (qr_x_mm - header_x_mm) - 4.0
    meta_h_mm = 25.0
    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.setFillColor(colors.HexColor("#F8FAFC"))
    c.setLineWidth(0.7)
    c.roundRect(header_x_mm * mm, to_rl_y(meta_top_mm, meta_h_mm), meta_w_mm * mm, meta_h_mm * mm, 2 * mm, fill=1, stroke=1)

    name_label = "Nama Mahasiswa" if student.is_campus else "Nama Siswa"
    id_label = "NIM" if student.is_campus else "NIS"
    group_label = "Halaqah" if student.is_campus else "Kelompok"
    c.setFillColor(colors.HexColor("#1E293B"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString((header_x_mm + 3.0) * mm, to_rl_y(meta_top_mm + 5.5), f"{name_label} : {student.student_name}")
    c.setFont("Helvetica", 8.0)
    c.drawString((header_x_mm + 3.0) * mm, to_rl_y(meta_top_mm + 11.0), f"{id_label}         : {student.nis}")
    c.drawString((header_x_mm + 3.0) * mm, to_rl_y(meta_top_mm + 16.5), f"{group_label}  : {student.group_name} ({student.grade_level})")
    c.drawString(
        (header_x_mm + 3.0) * mm,
        to_rl_y(meta_top_mm + 22.0),
        f"Pekan / TA : Pekan {week.week_number} ({week.date_range_label}) • {week.academic_year}",
    )

    # 4. Compute 10x7 grid coordinates directly against full A4 page (matching alignment.py 1240x1754 warp)
    grid_cfg = layout["grid"]
    grid_x_mm = float(grid_cfg["origin_x_ratio"]) * page_w_mm
    grid_y_mm = float(grid_cfg["origin_y_ratio"]) * page_h_mm
    grid_w_mm = float(grid_cfg["width_ratio"]) * page_w_mm
    grid_h_mm = float(grid_cfg["height_ratio"]) * page_h_mm

    c.setFillColor(colors.HexColor("#334155"))
    c.setFont("Helvetica-Oblique", 7.5)
    c.drawString(
        14.0 * mm,
        to_rl_y(grid_y_mm - 10.5),
        "Petunjuk: Hitamkan / centang penuh kotak di bawah ini setiap hari sesuai amalan yang dikerjakan.",
    )

    rows = int(grid_cfg["rows"])
    cols = int(grid_cfg["cols"])
    pad_ratio = float(grid_cfg["cell_padding_ratio"])
    days: list[str] = grid_cfg["days"]
    items: list[dict[str, Any]] = grid_cfg["items"]

    cell_w_mm = grid_w_mm / cols
    cell_h_mm = grid_h_mm / rows
    label_col_x_mm = 14.0
    label_col_w_mm = grid_x_mm - label_col_x_mm

    # Day header bar
    header_bar_h_mm = 7.5
    header_bar_top_mm = grid_y_mm - header_bar_h_mm
    c.setFillColor(colors.HexColor("#065F46"))
    c.setStrokeColor(colors.HexColor("#065F46"))
    c.rect(label_col_x_mm * mm, to_rl_y(header_bar_top_mm, header_bar_h_mm), (label_col_w_mm + grid_w_mm) * mm, header_bar_h_mm * mm, fill=1, stroke=1)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString((label_col_x_mm + 2.5) * mm, to_rl_y(header_bar_top_mm + 5.2), "Amalan Yaumiyah")
    for c_idx, day in enumerate(days[:cols]):
        col_center_x = grid_x_mm + (c_idx + 0.5) * cell_w_mm
        c.drawCentredString(col_center_x * mm, to_rl_y(header_bar_top_mm + 5.2), day)

    # Outer table border & row bands
    for r_idx, item in enumerate(items[:rows]):
        row_top_mm = grid_y_mm + r_idx * cell_h_mm

        # Alternating subtle row background on label column only (keep checkbox area pure white for clean OMR thresholding)
        if r_idx % 2 == 1:
            c.setFillColor(colors.HexColor("#F1F5F9"))
            c.setStrokeColor(colors.HexColor("#CBD5E1"))
            c.rect(label_col_x_mm * mm, to_rl_y(row_top_mm, cell_h_mm), label_col_w_mm * mm, cell_h_mm * mm, fill=1, stroke=0)

        # Row separator line across full table
        c.setStrokeColor(colors.HexColor("#94A3B8"))
        c.setLineWidth(0.5)
        c.line(
            label_col_x_mm * mm,
            to_rl_y(row_top_mm + cell_h_mm),
            (grid_x_mm + grid_w_mm) * mm,
            to_rl_y(row_top_mm + cell_h_mm),
        )

        # Item text
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Helvetica-Bold", 8.0)
        c.drawString((label_col_x_mm + 2.0) * mm, to_rl_y(row_top_mm + cell_h_mm * 0.48), f"{r_idx + 1}. {item['label']}")
        c.setFillColor(colors.HexColor("#64748B"))
        c.setFont("Helvetica", 6.5)
        c.drawString((label_col_x_mm + 5.5) * mm, to_rl_y(row_top_mm + cell_h_mm * 0.78), f"({item['category'].upper()})")

        # Draw 7 uniform padded OMR checkbox squares
        pad_x_mm = cell_w_mm * pad_ratio
        pad_y_mm = cell_h_mm * pad_ratio
        box_w_mm = cell_w_mm - 2.0 * pad_x_mm
        box_h_mm = cell_h_mm - 2.0 * pad_y_mm
        square_mm = min(box_w_mm, box_h_mm)
        offset_x_mm = (cell_w_mm - square_mm) / 2.0
        offset_y_mm = (cell_h_mm - square_mm) / 2.0

        for c_idx in range(cols):
            cell_left_mm = grid_x_mm + c_idx * cell_w_mm
            box_left_mm = cell_left_mm + offset_x_mm
            box_top_mm = row_top_mm + offset_y_mm

            # Light cell divider
            c.setStrokeColor(colors.HexColor("#E2E8F0"))
            c.setLineWidth(0.4)
            c.line(cell_left_mm * mm, to_rl_y(grid_y_mm), cell_left_mm * mm, to_rl_y(grid_y_mm + grid_h_mm))

            # Crisp black OMR checkbox square
            c.setStrokeColor(colors.HexColor("#0F172A"))
            c.setFillColor(colors.white)
            c.setLineWidth(1.1)
            c.rect(
                box_left_mm * mm,
                to_rl_y(box_top_mm, square_mm),
                square_mm * mm,
                square_mm * mm,
                fill=1,
                stroke=1,
            )

    # Outer border around label + grid
    c.setStrokeColor(colors.HexColor("#334155"))
    c.setLineWidth(0.9)
    c.rect(label_col_x_mm * mm, to_rl_y(grid_y_mm, grid_h_mm), (label_col_w_mm + grid_w_mm) * mm, grid_h_mm * mm, fill=0, stroke=1)

    # Footer / Parent & Mentor Sign-off centered between bottom-left and bottom-right ArUco markers
    footer_y_mm = grid_y_mm + grid_h_mm + 13.0
    c.setFillColor(colors.HexColor("#334155"))
    c.setFont("Helvetica", 8.0)
    c.drawString(30.0 * mm, to_rl_y(footer_y_mm), "Paraf Orang Tua / Wali: ____________________")
    c.drawString(114.0 * mm, to_rl_y(footer_y_mm), "Paraf Mentor: ____________________")

    c.setFont("Helvetica", 6.5)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawCentredString(
        (page_w_mm / 2.0) * mm,
        to_rl_y(footer_y_mm + 6.5),
        f"Layout {layout['layout_version']} • Jangan melipat atau mencoret 4 kotak marker sudut (ArUco 0-3)",
    )


def generate_yaumiyah_pdf(student: YaumiyahStudentSheetData, week: YaumiyahWeekSheetData) -> bytes:
    """Generate a single-page A4 Yaumiyah PDF using coordinates from shared/omr_layout_v1.json."""
    return generate_group_yaumiyah_pdf([student], week)


def generate_group_yaumiyah_pdf(
    students: Sequence[YaumiyahStudentSheetData],
    week: YaumiyahWeekSheetData,
) -> bytes:
    """Generate a multi-page A4 Yaumiyah PDF for all students in a group."""
    layout = load_omr_layout()
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    c.setTitle(f"Lembar Amalan Yaumiyah - Pekan {week.week_number}")
    c.setAuthor("Sekolah Alam Purwakarta")

    for idx, student in enumerate(students):
        if idx > 0:
            c.showPage()
        _draw_yaumiyah_page(c, student, week, layout)

    c.save()
    buffer.seek(0)
    return buffer.getvalue()
