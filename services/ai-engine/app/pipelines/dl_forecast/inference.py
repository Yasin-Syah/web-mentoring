from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy.orm import Session
import torch

from app.pipelines.dl_forecast.feature_store import build_all_student_windows_from_dw
from app.pipelines.dl_forecast.model import MultiTaskMentoringGRU
from app.pipelines.dl_forecast.simulator import RISK_LABELS


def _default_gru_model_path() -> Path:
    service_root = Path(__file__).resolve().parents[3]
    return service_root / "models" / "multitask_gru_v1.pt"


@lru_cache(maxsize=1)
def load_gru_checkpoint(model_path_str: str) -> tuple[MultiTaskMentoringGRU, list[str], dict[str, Any], torch.device]:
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
    resolved = str(Path(model_path) if model_path else _default_gru_model_path())
    model, risk_labels, _, device = load_gru_checkpoint(resolved)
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
    """Read student histories from dw.fact_weekly_mentoring, run batch GRU, and update predictions."""
    entries = build_all_student_windows_from_dw(db)
    if not entries:
        return {"students_predicted": 0, "predictions": []}

    resolved = str(Path(model_path) if model_path else _default_gru_model_path())
    model, risk_labels, _, device = load_gru_checkpoint(resolved)

    batch_np = np.stack([e["window_x"] for e in entries], axis=0)
    x_tensor = torch.from_numpy(batch_np).float().to(device)
    with torch.no_grad():
        pred_pct, risk_logits, attn_weights = model(x_tensor)
        pred_pct_np = pred_pct.cpu().numpy() * 100.0
        probs_np = torch.softmax(risk_logits, dim=-1).cpu().numpy()
        attn_np = attn_weights.cpu().numpy()

    predictions_out: list[dict[str, Any]] = []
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

    db.commit()
    return {
        "students_predicted": len(predictions_out),
        "predictions": predictions_out,
    }
