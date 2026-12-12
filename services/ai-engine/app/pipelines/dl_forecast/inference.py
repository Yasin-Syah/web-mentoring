from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from app.pipelines.dl_forecast.feature_store import build_all_student_windows_from_dw
from app.pipelines.dl_forecast.simulator import RISK_LABELS

try:
    import torch
    from app.pipelines.dl_forecast.model import MultiTaskMentoringGRU

    _TORCH_AVAILABLE = True
except ImportError:
    torch = None  # type: ignore[assignment]
    MultiTaskMentoringGRU = None  # type: ignore[assignment]
    _TORCH_AVAILABLE = False


def _default_gru_model_path() -> Path:
    service_root = Path(__file__).resolve().parents[3]
    return service_root / "models" / "multitask_gru_v1.pt"


def _predict_numpy_fallback(window_x: np.ndarray) -> dict[str, Any]:
    """Lightweight cloud fallback (when PyTorch is not installed on 512 MB free host)."""
    mask = window_x[:, 6] > 0.5
    valid_indices = np.where(mask)[0]
    t_len = window_x.shape[0]
    attn = np.zeros(t_len, dtype=np.float32)

    if len(valid_indices) == 0:
        attn[-1] = 1.0
        return {
            "predicted_next_week_pct": 75.0,
            "risk_category": RISK_LABELS[0],
            "risk_probabilities": {RISK_LABELS[0]: 0.7, RISK_LABELS[1]: 0.2, RISK_LABELS[2]: 0.1},
            "attention_weights": [round(float(w), 4) for w in attn],
        }

    raw_w = np.exp(np.linspace(-1.0, 0.4, len(valid_indices)))
    raw_w = raw_w / np.sum(raw_w)
    attn[valid_indices] = raw_w

    yaumiyah_vals = window_x[valid_indices, 0] * 100.0
    prayer_vals = window_x[valid_indices, 1] * 100.0
    weighted_pct = float(np.sum(yaumiyah_vals * raw_w))

    slope = 0.0
    if len(yaumiyah_vals) >= 2:
        slope = float(yaumiyah_vals[-1] - yaumiyah_vals[-2]) * 0.35

    pred_pct = float(np.clip(weighted_pct + slope, 0.0, 100.0))
    latest_prayer = float(prayer_vals[-1])

    if pred_pct < 60.0 or (pred_pct < 68.0 and slope < -4.0) or latest_prayer < 60.0:
        risk_cat = RISK_LABELS[2]
        probs = {RISK_LABELS[0]: 0.1, RISK_LABELS[1]: 0.25, RISK_LABELS[2]: 0.65}
    elif pred_pct < 75.0 or slope < -3.0:
        risk_cat = RISK_LABELS[1]
        probs = {RISK_LABELS[0]: 0.25, RISK_LABELS[1]: 0.55, RISK_LABELS[2]: 0.2}
    else:
        risk_cat = RISK_LABELS[0]
        probs = {RISK_LABELS[0]: 0.75, RISK_LABELS[1]: 0.2, RISK_LABELS[2]: 0.05}

    return {
        "predicted_next_week_pct": round(pred_pct, 2),
        "risk_category": risk_cat,
        "risk_probabilities": probs,
        "attention_weights": [round(float(w), 4) for w in attn],
    }


@lru_cache(maxsize=1)
def load_gru_checkpoint(model_path_str: str) -> tuple[Any, list[str], dict[str, Any], Any]:
    if not _TORCH_AVAILABLE or torch is None or MultiTaskMentoringGRU is None:
        raise RuntimeError("PyTorch tidak terpasang pada lingkungan ringan ini.")
    model_path = Path(model_path_str)
    if not model_path.exists():
        raise FileNotFoundError(
            f"Model MultiTaskMentoringGRU tidak ditemukan di {model_path}. Jalankan train_gru.py terlebih dahulu."
        )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ckpt = torch.load(model_path, map_location=device, weights_only=True)
    model = MultiTaskMentoringGRU(
        input_dim=int(ckpt.get("input_dim", 7)),
        hidden_dim=int(ckpt.get("hidden_dim", 32)),
        dropout=0.3,
    )
    model.load_state_dict(ckpt["model_state_dict"])
    model.to(device)
    model.eval()
    risk_labels = list(ckpt.get("risk_labels", RISK_LABELS))
    return model, risk_labels, ckpt, device


def predict_student_next_week(
    window_x: np.ndarray,
    model_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run single-student inference on shape (T, 7) window."""
    resolved_path = Path(model_path) if model_path else _default_gru_model_path()
    if not _TORCH_AVAILABLE or not resolved_path.exists():
        return _predict_numpy_fallback(window_x)

    model, risk_labels, _, device = load_gru_checkpoint(str(resolved_path))
    x_tensor = torch.from_numpy(window_x[np.newaxis, :, :]).float().to(device)
    with torch.no_grad():
        pred_pct, risk_logits, attn_weights = model(x_tensor)
        probs = torch.softmax(risk_logits, dim=-1).cpu().numpy()[0]
        risk_idx = int(np.argmax(probs))

    return {
        "predicted_next_week_pct": round(float(pred_pct.cpu().item() * 100.0), 2),
        "risk_category": risk_labels[risk_idx],
        "risk_probabilities": {
            label: round(float(probs[i]), 4) for i, label in enumerate(risk_labels)
        },
        "attention_weights": [round(float(w), 4) for w in attn_weights.cpu().numpy()[0]],
    }


def run_dl_forecast_for_dw(
    db: Session,
    model_path: str | Path | None = None,
) -> dict[str, Any]:
    """Read student histories from dw.fact_weekly_mentoring, run batch GRU (or cloud fallback), and update predictions."""
    entries = build_all_student_windows_from_dw(db)
    if not entries:
        return {"students_predicted": 0, "predictions": []}

    resolved_path = Path(model_path) if model_path else _default_gru_model_path()
    use_torch = _TORCH_AVAILABLE and resolved_path.exists()

    predictions_out: list[dict[str, Any]] = []
    if use_torch:
        model, risk_labels, _, device = load_gru_checkpoint(str(resolved_path))
        batch_np = np.stack([e["window_x"] for e in entries], axis=0)
        x_tensor = torch.from_numpy(batch_np).float().to(device)
        with torch.no_grad():
            pred_pct, risk_logits, attn_weights = model(x_tensor)
            pred_pct_np = pred_pct.cpu().numpy() * 100.0
            probs_np = torch.softmax(risk_logits, dim=-1).cpu().numpy()
            attn_np = attn_weights.cpu().numpy()

        for idx, entry in enumerate(entries):
            next_pct = round(float(pred_pct_np[idx]), 2)
            risk_idx = int(np.argmax(probs_np[idx]))
            risk_cat = risk_labels[risk_idx]

            latest_fact = entry["latest_fact"]
            latest_fact.predicted_next_week_pct = next_pct
            latest_fact.risk_category = risk_cat

            predictions_out.append(
                {
                    "student_id": str(entry["student_id"]),
                    "full_name": entry["latest_dim_student"].full_name,
                    "week_number": entry["latest_dim_week"].week_number,
                    "current_pct": latest_fact.yaumiyah_completion_pct,
                    "predicted_next_week_pct": next_pct,
                    "risk_category": risk_cat,
                    "attention_weights": [round(float(w), 4) for w in attn_np[idx]],
                }
            )
    else:
        for entry in entries:
            res = _predict_numpy_fallback(entry["window_x"])
            latest_fact = entry["latest_fact"]
            latest_fact.predicted_next_week_pct = res["predicted_next_week_pct"]
            latest_fact.risk_category = res["risk_category"]
            predictions_out.append(
                {
                    "student_id": str(entry["student_id"]),
                    "full_name": entry["latest_dim_student"].full_name,
                    "week_number": entry["latest_dim_week"].week_number,
                    "current_pct": latest_fact.yaumiyah_completion_pct,
                    "predicted_next_week_pct": res["predicted_next_week_pct"],
                    "risk_category": res["risk_category"],
                    "attention_weights": res["attention_weights"],
                }
            )

    db.commit()
    return {
        "students_predicted": len(predictions_out),
        "predictions": predictions_out,
    }
