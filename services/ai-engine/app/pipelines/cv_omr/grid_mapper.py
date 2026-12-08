from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from app.core.config import load_omr_layout


@dataclass(frozen=True)
class CellBox:
    row_index: int
    col_index: int
    item_code: str
    item_label: str
    day_index: int
    day_label: str
    x1: int
    y1: int
    x2: int
    y2: int


def get_reference_frame_mm(layout: dict[str, Any] | None = None) -> tuple[float, float, float, float]:
    """Return (ref_x0_mm, ref_y0_mm, ref_w_mm, ref_h_mm) bounded by the 4 ArUco marker centers."""
    cfg = layout or load_omr_layout()
    aruco_cfg = cfg["aruco"]
    half = float(aruco_cfg["marker_size_mm"]) / 2.0
    corners = aruco_cfg["corners"]
    ref_x0 = float(corners["top_left"]["x_mm"]) + half
    ref_y0 = float(corners["top_left"]["y_mm"]) + half
    ref_x1 = float(corners["top_right"]["x_mm"]) + half
    ref_y1 = float(corners["bottom_left"]["y_mm"]) + half
    return ref_x0, ref_y0, ref_x1 - ref_x0, ref_y1 - ref_y0


def get_cell_boxes_px(layout: dict[str, Any] | None = None) -> list[CellBox]:
    """Compute exact inner checkbox bounding boxes in warped pixel space from shared/omr_layout_v1.json."""
    cfg = layout or load_omr_layout()
    warped_w = int(cfg["page"]["warped_width_px"])
    warped_h = int(cfg["page"]["warped_height_px"])
    grid = cfg["grid"]

    rows = int(grid["rows"])
    cols = int(grid["cols"])
    pad_ratio = float(grid["cell_padding_ratio"])

    gx = float(grid["origin_x_ratio"]) * warped_w
    gy = float(grid["origin_y_ratio"]) * warped_h
    gw = float(grid["width_ratio"]) * warped_w
    gh = float(grid["height_ratio"]) * warped_h

    cell_w = gw / cols
    cell_h = gh / rows
    pad_x = cell_w * pad_ratio
    pad_y = cell_h * pad_ratio

    items = grid["items"]
    days = grid["days"]

    boxes: list[CellBox] = []
    for r_idx, item in enumerate(items[:rows]):
        for c_idx, day_label in enumerate(days[:cols]):
            cx1 = int(round(gx + c_idx * cell_w + pad_x))
            cy1 = int(round(gy + r_idx * cell_h + pad_y))
            cx2 = int(round(gx + (c_idx + 1) * cell_w - pad_x))
            cy2 = int(round(gy + (r_idx + 1) * cell_h - pad_y))
            boxes.append(
                CellBox(
                    row_index=r_idx,
                    col_index=c_idx,
                    item_code=item["code"],
                    item_label=item["label"],
                    day_index=c_idx + 1,
                    day_label=day_label,
                    x1=cx1,
                    y1=cy1,
                    x2=cx2,
                    y2=cy2,
                )
            )
    return boxes


def crop_grid_cells(
    warped_bgr: np.ndarray,
    layout: dict[str, Any] | None = None,
    target_size: int = 96,
) -> list[tuple[CellBox, np.ndarray]]:
    """Crop all 70 checkbox cells using padding ratio from omr_layout_v1.json and resize to 96x96 RGB."""
    boxes = get_cell_boxes_px(layout)
    h, w = warped_bgr.shape[:2]
    results: list[tuple[CellBox, np.ndarray]] = []
    for box in boxes:
        # Trim printed checkbox border so only interior mark region is fed to the classifier
        inset_x = max(6, int(round((box.x2 - box.x1) * 0.10)))
        inset_y = max(6, int(round((box.y2 - box.y1) * 0.10)))
        x1 = max(0, min(box.x1 + inset_x, w - 2))
        y1 = max(0, min(box.y1 + inset_y, h - 2))
        x2 = max(x1 + 1, min(box.x2 - inset_x, w))
        y2 = max(y1 + 1, min(box.y2 - inset_y, h))
        patch_bgr = warped_bgr[y1:y2, x1:x2]
        patch_rgb = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(patch_rgb, (target_size, target_size), interpolation=cv2.INTER_AREA)
        results.append((box, resized))
    return results
