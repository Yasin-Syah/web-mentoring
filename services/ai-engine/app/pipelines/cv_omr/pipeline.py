from functools import lru_cache
from pathlib import Path
import time
from typing import Any
import uuid

import cv2
import numpy as np
import torch

from app.core.config import get_settings, load_omr_layout
from app.pipelines.cv_omr.alignment import align_yaumiyah_sheet
from app.pipelines.cv_omr.grid_mapper import crop_grid_cells
from app.pipelines.cv_omr.preprocess import normalize_outdoor_lighting
from app.pipelines.cv_omr.qr_reader import decode_qr_payload
from app.pipelines.cv_omr.train_classifier import (
    IMAGENET_MEAN,
    IMAGENET_STD,
    build_mobilenet_v3_small,
)


def _default_model_path() -> Path:
    service_root = Path(__file__).resolve().parents[3]
    return service_root / "models" / "omr_mobilenetv3_v1.pt"


@lru_cache(maxsize=1)
def _load_omr_model(model_path_str: str) -> tuple[torch.nn.Module, list[str], torch.device]:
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


def _cells_to_tensor(cell_rgb_images: list[np.ndarray], device: torch.device) -> torch.Tensor:
    batch_np = np.stack(cell_rgb_images, axis=0).astype(np.float32) / 255.0  # (N, 96, 96, 3)
    mean = np.array(IMAGENET_MEAN, dtype=np.float32).reshape(1, 1, 1, 3)
    std = np.array(IMAGENET_STD, dtype=np.float32).reshape(1, 1, 1, 3)
    batch_norm = (batch_np - mean) / std
    batch_chw = np.transpose(batch_norm, (0, 3, 1, 2))  # (N, 3, 96, 96)
    return torch.from_numpy(batch_chw).to(device)


def run_omr_pipeline(
    image_path: str,
    confidence_threshold: float = 0.85,
    model_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run end-to-end OMR CV pipeline: ArUco align -> QR decode -> LAB normalize -> MobileNetV3 batch inference."""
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

    resolved_model_path = str(Path(model_path) if model_path else _default_model_path())
    model, classes, device = _load_omr_model(resolved_model_path)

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

    latency_ms = int(round((time.perf_counter() - t_start) * 1000))
    return {
        "warped_image_path": str(warped_path),
        "warped_image_url": warped_image_url,
        "qr_payload": qr_payload,
        "layout_version": layout["layout_version"],
        "latency_ms": latency_ms,
        "cells": cells_output,
    }
