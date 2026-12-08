import json
from typing import Any

import cv2
import numpy as np

from app.core.config import load_omr_layout


def _try_decode_qr(detector: cv2.QRCodeDetector, img: np.ndarray) -> str:
    data, _, _ = detector.detectAndDecode(img)
    if data:
        return data
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(gray)
    data, _, _ = detector.detectAndDecode(clahe)
    if data:
        return data
    _, otsu = cv2.threshold(clahe, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    data, _, _ = detector.detectAndDecode(otsu)
    return data or ""


def decode_qr_payload(
    warped_bgr: np.ndarray,
    layout: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Crop upper-right QR region guided by omr_layout_v1.json and decode JSON payload."""
    _ = layout or load_omr_layout()
    h, w = warped_bgr.shape[:2]

    # Upper-right ROI covering QR placement below ArUco ID 1 and above the grid
    x1 = int(w * 0.62)
    x2 = int(w * 0.96)
    y1 = int(h * 0.03)
    y2 = int(h * 0.25)
    roi = warped_bgr[y1:y2, x1:x2]

    detector = cv2.QRCodeDetector()
    raw_text = _try_decode_qr(detector, roi)

    if not raw_text:
        # Fallback to full top header region
        top_roi = warped_bgr[0 : int(h * 0.30), int(w * 0.45) : w]
        raw_text = _try_decode_qr(detector, top_roi)

    if not raw_text:
        return None

    try:
        parsed = json.loads(raw_text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        return {"raw_text": raw_text}
    return None
