from functools import lru_cache
from pathlib import Path
import time
from typing import Any
import uuid

import cv2
import numpy as np

from app.core.config import get_settings, load_omr_layout
from app.pipelines.cv_omr.alignment import align_yaumiyah_sheet
from app.pipelines.cv_omr.grid_mapper import crop_grid_cells
from app.pipelines.cv_omr.preprocess import normalize_outdoor_lighting
from app.pipelines.cv_omr.qr_reader import decode_qr_payload

try:
    import torch
    from app.pipelines.cv_omr.train_classifier import (
        IMAGENET_MEAN,
        IMAGENET_STD,
        build_mobilenet_v3_small,
    )

    _TORCH_AVAILABLE = True
except ImportError:
    torch = None  # type: ignore[assignment]
    IMAGENET_MEAN = (0.485, 0.456, 0.406)
    IMAGENET_STD = (0.229, 0.224, 0.225)
    build_mobilenet_v3_small = None  # type: ignore[assignment]
    _TORCH_AVAILABLE = False


def _default_model_path() -> Path:
    service_root = Path(__file__).resolve().parents[3]
    return service_root / "models" / "omr_mobilenetv3_v1.pt"


@lru_cache(maxsize=1)
def _load_omr_model(model_path_str: str) -> tuple[Any, list[str], Any]:
    if not _TORCH_AVAILABLE or torch is None or build_mobilenet_v3_small is None:
        raise RuntimeError("PyTorch tidak terpasang pada lingkungan ringan ini.")
    model_path = Path(model_path_str)
    if not model_path.exists():
        raise FileNotFoundError(
            f"Model OMR MobileNetV3 tidak ditemukan di {model_path}. Jalankan train_classifier.py terlebih dahulu."
        )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ckpt = torch.load(model_path, map_location=device, weights_only=True)
    classes: list[str] = list(ckpt["classes"])
    model = build_mobilenet_v3_small(num_classes=len(classes), pretrained=False)
    model.load_state_dict(ckpt["model_state_dict"])
    model.to(device)
    model.eval()
    return model, classes, device


def _cells_to_tensor(cell_rgb_images: list[np.ndarray], device: Any) -> Any:
    batch_np = np.stack(cell_rgb_images, axis=0).astype(np.float32) / 255.0  # (N, 96, 96, 3)
    mean = np.array(IMAGENET_MEAN, dtype=np.float32).reshape(1, 1, 1, 3)
    std = np.array(IMAGENET_STD, dtype=np.float32).reshape(1, 1, 1, 3)
    batch_norm = (batch_np - mean) / std
    batch_chw = np.transpose(batch_norm, (0, 3, 1, 2))  # (N, 3, 96, 96)
    return torch.from_numpy(batch_chw).to(device)


def _classify_cells_opencv_fallback(
    cropped_cells: list[tuple[Any, np.ndarray]],
    confidence_threshold: float,
) -> list[dict[str, Any]]:
    """Lightweight OpenCV ink-density fallback when PyTorch MobileNetV3 is unavailable in 512 MB cloud."""
    cells_output: list[dict[str, Any]] = []
    for box, cell_rgb in cropped_cells:
        gray = cv2.cvtColor(cell_rgb, cv2.COLOR_RGB2GRAY)
        h, w = gray.shape
        my, mx = int(h * 0.18), int(w * 0.18)
        inner = gray[my : h - my, mx : w - mx]
        dark_ratio = float(np.mean(inner < 175))

        if dark_ratio >= 0.085:
            predicted_label = "done"
            confidence = min(0.97, 0.80 + (dark_ratio - 0.085) * 2.0)
        elif dark_ratio <= 0.035:
            predicted_label = "missed"
            confidence = min(0.97, 0.84 + (0.035 - dark_ratio) * 3.0)
        else:
            predicted_label = "ambiguous"
            confidence = 0.65

        ai_status = "ambiguous" if confidence < confidence_threshold else predicted_label
        cells_output.append(
            {
                "item_code": box.item_code,
                "item_label": box.item_label,
                "day_index": box.day_index,
                "day_label": box.day_label,
                "ai_status": ai_status,
                "ai_confidence": round(confidence, 4),
                "final_status": ai_status,
            }
        )
    return cells_output


def run_omr_pipeline(
    image_path: str,
    confidence_threshold: float = 0.85,
    model_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run end-to-end OMR CV pipeline: ArUco align -> QR decode -> LAB normalize -> MobileNetV3 (or OpenCV fallback)."""
    t_start = time.perf_counter()

    src_path = Path(image_path)
    image_bgr = cv2.imread(str(src_path), cv2.IMREAD_COLOR)
    if image_bgr is None:
        raise ValueError(f"Tidak dapat membaca berkas gambar: {image_path}")

    layout = load_omr_layout()
    warped_bgr = align_yaumiyah_sheet(image_bgr, layout=layout)

    settings = get_settings()
    warped_filename = f"warped_{uuid.uuid4().hex[:12]}.jpg"
    warped_path = settings.storage_path / "warped" / warped_filename
    cv2.imwrite(str(warped_path), warped_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    warped_image_url = f"/storage/warped/{warped_filename}"

    qr_payload = decode_qr_payload(warped_bgr, layout=layout)
    normalized_bgr = normalize_outdoor_lighting(warped_bgr)
    cropped_cells = crop_grid_cells(normalized_bgr, layout=layout, target_size=96)

    resolved_model_path = Path(model_path) if model_path else _default_model_path()
    mode = "cv_opencv_fallback_v1"
    if _TORCH_AVAILABLE and resolved_model_path.exists():
        mode = "cv_mobilenetv3_v1"
        model, classes, device = _load_omr_model(str(resolved_model_path))
        cell_tensors = _cells_to_tensor([img for _, img in cropped_cells], device=device)
        with torch.no_grad():
            logits = model(cell_tensors)
            probs = torch.softmax(logits, dim=1).cpu().numpy()

        cells_output: list[dict[str, Any]] = []
        for (box, _), prob_vec in zip(cropped_cells, probs):
            best_idx = int(np.argmax(prob_vec))
            confidence = float(prob_vec[best_idx])
            predicted_label = classes[best_idx]
            ai_status = "ambiguous" if confidence < confidence_threshold else predicted_label
            cells_output.append(
                {
                    "item_code": box.item_code,
                    "item_label": box.item_label,
                    "day_index": box.day_index,
                    "day_label": box.day_label,
                    "ai_status": ai_status,
                    "ai_confidence": round(confidence, 4),
                    "final_status": ai_status,
                }
            )
    else:
        cells_output = _classify_cells_opencv_fallback(cropped_cells, confidence_threshold)

    latency_ms = int(round((time.perf_counter() - t_start) * 1000))
    return {
        "layout_version": str(layout.get("layout_version", "v1")),
        "mode": mode,
        "warped_image_path": str(warped_path),
        "warped_image_url": warped_image_url,
        "qr_payload": qr_payload,
        "cells": cells_output,
        "latency_ms": latency_ms,
    }
