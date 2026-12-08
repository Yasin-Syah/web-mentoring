import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
)
import torch

from app.pipelines.dl_forecast.feature_store import build_windows_from_records
from app.pipelines.dl_forecast.inference import load_gru_checkpoint
from app.pipelines.dl_forecast.simulator import (
    RISK_LABELS,
    assign_risk_label,
    simulate_pedagogical_trajectories,
)


def _last_valid_pct(window_x: np.ndarray) -> float:
    # Last timestep is always the most recent real week
    return float(window_x[-1, 0] * 100.0)


def _moving_avg_3_pct(window_x: np.ndarray) -> float:
    valid_mask = window_x[:, -1] > 0.5
    valid_vals = window_x[valid_mask, 0] * 100.0
    if len(valid_vals) == 0:
        return 0.0
    return float(np.mean(valid_vals[-3:]))


def _save_learning_curve(history: dict, out_path: Path) -> None:
    epochs = list(range(1, len(history["train_loss"]) + 1))
    fig, ax = plt.subplots(figsize=(6.8, 4.2))
    ax.plot(epochs, history["train_loss"], label="Train Loss", color="#047857", linewidth=2)
    ax.plot(epochs, history["val_loss"], label="Validation Loss", color="#0284c7", linewidth=2)
    ax.set_title("AI414 Multi-Task GRU Learning Curve")
    ax.set_xlabel("Epoch")
    ax.set_ylabel("Multi-Task Loss (Huber + 0.5 CE)")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def _save_confusion_matrix(cm: np.ndarray, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(5.6, 4.8))
    im = ax.imshow(cm, interpolation="nearest", cmap=plt.cm.Blues)
    ax.figure.colorbar(im, ax=ax)
    ax.set(
        xticks=np.arange(len(RISK_LABELS)),
        yticks=np.arange(len(RISK_LABELS)),
        xticklabels=RISK_LABELS,
        yticklabels=RISK_LABELS,
        title="Risk Classification Confusion Matrix (GRU)",
        ylabel="Ground Truth",
        xlabel="Predicted Risk",
    )
    thresh = cm.max() / 2.0 if cm.max() > 0 else 0.5
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(
                j,
                i,
                format(cm[i, j], "d"),
                ha="center",
                va="center",
                color="white" if cm[i, j] > thresh else "black",
                fontweight="bold",
            )
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def _save_attention_sample(attn_weights: np.ndarray, out_path: Path) -> None:
    labels = [f"t-{i}" if i > 0 else "t" for i in range(len(attn_weights) - 1, -1, -1)]
    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    bars = ax.bar(labels, attn_weights, color="#0d9488", width=0.5)
    ax.set_title("Sample Temporal Attention Weights (6-Week Window)")
    ax.set_ylabel("Attention Weight")
    ax.set_ylim(0, max(0.5, float(np.max(attn_weights)) + 0.12))
    ax.bar_label(bars, fmt="%.3f", padding=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def evaluate_dl_models(model_path: Path, output_dir: Path, seed: int = 42) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    splits = simulate_pedagogical_trajectories(num_students=300, num_weeks=16, seed=seed)

    X_train, y_reg_train, y_cls_train, _ = build_windows_from_records(splits["train"])
    X_test, y_reg_test, y_cls_test, _ = build_windows_from_records(splits["test"])

    y_pct_true = y_reg_test * 100.0

    # 1. Naive Last-Value
    naive_pct = np.array([_last_valid_pct(w) for w in X_test])
    naive_cls = np.array([assign_risk_label(_last_valid_pct(w), p) for w, p in zip(X_test, naive_pct)])

    # 2. 3-Week Moving Average
    ma3_pct = np.array([_moving_avg_3_pct(w) for w in X_test])
    ma3_cls = np.array([assign_risk_label(_last_valid_pct(w), p) for w, p in zip(X_test, ma3_pct)])

    # 3. Ridge + Logistic Regression on flattened window
    X_train_flat = X_train.reshape(len(X_train), -1)
    X_test_flat = X_test.reshape(len(X_test), -1)
    ridge = Ridge(alpha=1.0).fit(X_train_flat, y_reg_train * 100.0)
    ridge_pct = np.clip(ridge.predict(X_test_flat), 0.0, 100.0)
    logreg = LogisticRegression(max_iter=1000, class_weight="balanced").fit(X_train_flat, y_cls_train)
    logreg_cls = logreg.predict(X_test_flat)

    # 4. Multi-Task GRU + Attention
    model, _, ckpt, device = load_gru_checkpoint(str(model_path))
    with torch.no_grad():
        pred_pct_t, risk_logits_t, attn_t = model(torch.from_numpy(X_test).float().to(device))
        gru_pct = pred_pct_t.cpu().numpy() * 100.0
        gru_cls = risk_logits_t.argmax(dim=-1).cpu().numpy()
        attn_np = attn_t.cpu().numpy()

    def _metrics(pred_p: np.ndarray, pred_c: np.ndarray) -> dict:
        mae = float(mean_absolute_error(y_pct_true, pred_p))
        rmse = float(np.sqrt(mean_squared_error(y_pct_true, pred_p)))
        macro_f1 = float(f1_score(y_cls_test, pred_c, average="macro"))
        return {
            "mae_pct": round(mae, 4),
            "rmse_pct": round(rmse, 4),
            "risk_macro_f1": round(macro_f1, 4),
        }

    benchmark = {
        "test_windows": len(X_test),
        "models": {
            "naive_last_value": _metrics(naive_pct, naive_cls),
            "moving_average_3w": _metrics(ma3_pct, ma3_cls),
            "ridge_logreg": _metrics(ridge_pct, logreg_cls),
            "multitask_gru_attention": _metrics(gru_pct, gru_cls),
        },
    }

    (output_dir / "benchmark_metrics.json").write_text(
        json.dumps(benchmark, indent=2), encoding="utf-8"
    )
    if "history" in ckpt:
        _save_learning_curve(ckpt["history"], output_dir / "learning_curve.png")
    _save_confusion_matrix(confusion_matrix(y_cls_test, gru_cls), output_dir / "confusion_matrix_risk.png")

    # Pick a sample with full 6-week history for attention visualization
    full_idx = next((i for i, w in enumerate(X_test) if np.all(w[:, -1] > 0.5)), 0)
    _save_attention_sample(attn_np[full_idx], output_dir / "temporal_attention_sample.png")

    print(f"AI414 DL evaluation artifacts saved to: {output_dir.resolve()}")
    print(json.dumps(benchmark, indent=2))
    return benchmark


if __name__ == "__main__":
    service_root = Path(__file__).resolve().parents[3]
    repo_root = Path(__file__).resolve().parents[5]
    parser = argparse.ArgumentParser(description="Benchmark Multi-Task GRU vs baselines")
    parser.add_argument("--model-path", default=str(service_root / "models" / "multitask_gru_v1.pt"))
    parser.add_argument("--output-dir", default=str(repo_root / "docs" / "konversi" / "ai414_dl_eval"))
    args = parser.parse_args()
    evaluate_dl_models(model_path=Path(args.model_path), output_dir=Path(args.output_dir))
