from typing import Any

import cv2
import numpy as np

from app.core.config import load_omr_layout

_ARUCO_DICT_MAP = {
    "DICT_4X4_50": cv2.aruco.DICT_4X4_50,
    "DICT_4X4_100": cv2.aruco.DICT_4X4_100,
    "DICT_5X5_50": cv2.aruco.DICT_5X5_50,
}


def _detect_marker_centroids(
    detector: cv2.aruco.ArucoDetector,
    gray: np.ndarray,
) -> dict[int, np.ndarray]:
    corners, ids, _ = detector.detectMarkers(gray)
    centroids: dict[int, np.ndarray] = {}
    if ids is None:
        return centroids
    for marker_corners, marker_id in zip(corners, ids.flatten()):
        mid = int(marker_id)
        if mid in (0, 1, 2, 3):
            centroids[mid] = marker_corners[0].mean(axis=0).astype(np.float32)
    return centroids


def align_yaumiyah_sheet(
    image_bgr: np.ndarray,
    layout: dict[str, Any] | None = None,
) -> np.ndarray:
    """Detect 4 ArUco corner markers (IDs 0-3) with CLAHE retry and warp to exact 1240x1754 A4 canvas."""
    cfg = layout or load_omr_layout()
    aruco_cfg = cfg["aruco"]
    page_cfg = cfg["page"]

    dict_id = _ARUCO_DICT_MAP.get(aruco_cfg["dictionary"], cv2.aruco.DICT_4X4_50)
    aruco_dict = cv2.aruco.getPredefinedDictionary(dict_id)
    detector_params = cv2.aruco.DetectorParameters()
    detector_params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(aruco_dict, detector_params)

    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    centroids = _detect_marker_centroids(detector, gray)

    # Auto-retry with CLAHE if any corner marker is missing
    if len(centroids) < 4:
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
        gray_clahe = clahe.apply(gray)
        retry_centroids = _detect_marker_centroids(detector, gray_clahe)
        for mid, pt in retry_centroids.items():
            centroids.setdefault(mid, pt)

    # Second retry with mild sharpening + CLAHE for shadow-heavy photos
    if len(centroids) < 4:
        clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        blurred = cv2.GaussianBlur(enhanced, (0, 0), 2.0)
        sharpened = cv2.addWeighted(enhanced, 1.5, blurred, -0.5, 0)
        retry2 = _detect_marker_centroids(detector, sharpened)
        for mid, pt in retry2.items():
            centroids.setdefault(mid, pt)

    missing = [mid for mid in (0, 1, 2, 3) if mid not in centroids]
    if missing:
        raise ValueError(
            f"Gagal mendeteksi seluruh 4 ArUco Marker (DICT_4X4_50). Marker belum terdeteksi: {missing}"
        )

    page_w_mm = float(page_cfg["width_mm"])
    page_h_mm = float(page_cfg["height_mm"])
    warped_w = int(page_cfg["warped_width_px"])
    warped_h = int(page_cfg["warped_height_px"])
    half_marker_mm = float(aruco_cfg["marker_size_mm"]) / 2.0

    src_pts: list[np.ndarray] = []
    dst_pts: list[list[float]] = []

    for corner_name in ("top_left", "top_right", "bottom_right", "bottom_left"):
        corner_cfg = aruco_cfg["corners"][corner_name]
        mid = int(corner_cfg["id"])
        x_mm = float(corner_cfg["x_mm"])
        y_mm = float(corner_cfg["y_mm"])
        src_pts.append(centroids[mid])
        dst_x = ((x_mm + half_marker_mm) / page_w_mm) * warped_w
        dst_y = ((y_mm + half_marker_mm) / page_h_mm) * warped_h
        dst_pts.append([dst_x, dst_y])

    src_arr = np.array(src_pts, dtype=np.float32)
    dst_arr = np.array(dst_pts, dtype=np.float32)

    matrix = cv2.getPerspectiveTransform(src_arr, dst_arr)
    warped = cv2.warpPerspective(
        image_bgr,
        matrix,
        (warped_w, warped_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return warped
