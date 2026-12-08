import argparse
import json
from pathlib import Path
import time

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
import torch
from torch.utils.data import DataLoader
from torchvision import datasets, transforms

from app.pipelines.cv_omr.pipeline import _load_omr_model
from app.pipelines.cv_omr.train_classifier import IMAGENET_MEAN, IMAGENET_STD

CLASSES = ["ambiguous", "done", "missed"]


def predict_otsu_baseline(img_bgr: np.ndarray) -> str:
    """Classical baseline: grayscale + Otsu threshold + dark pixel density ratio."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    dark_ratio = float(np.count_nonzero(thresh)) / float(thresh.size)
    if dark_ratio < 0.04:
        return "missed"
    if dark_ratio <= 0.24:
        return "done"
    return "ambiguous"


def _save_confusion_matrix(
    cm: np.ndarray,
    class_names: list[str],
    title: str,
    out_path: Path,
) -> None:
    fig, ax = plt.subplots(figsize=(5.5, 4.8))
    im = ax.imshow(cm, interpolation="nearest", cmap=plt.cm.Greens)
    ax.figure.colorbar(im, ax=ax)
    ax.set(
        xticks=np.arange(len(class_names)),
        yticks=np.arange(len(class_names)),
        xticklabels=class_names,
        yticklabels=class_names,
        title=title,
        ylabel="Ground Truth",
        xlabel="Predicted Label",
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


def _save_comparison_chart(metrics: dict, out_path: Path) -> None:
    labels = ["Accuracy", "Macro F1", "Done F1", "Ambiguous F1"]
    mb_vals = [
        metrics["mobilenetv3"]["accuracy"],
        metrics["mobilenetv3"]["macro_f1"],
        metrics["mobilenetv3"]["per_class"]["done"]["f1"],
        metrics["mobilenetv3"]["per_class"]["ambiguous"]["f1"],
    ]
    otsu_vals = [
        metrics["otsu_baseline"]["accuracy"],
        metrics["otsu_baseline"]["macro_f1"],
        metrics["otsu_baseline"]["per_class"]["done"]["f1"],
        metrics["otsu_baseline"]["per_class"]["ambiguous"]["f1"],
    ]

    x = np.arange(len(labels))
    width = 0.34
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    b1 = ax.bar(x - width / 2, mb_vals, width, label="MobileNetV3-Small", color="#047857")
    b2 = ax.bar(x + width / 2, otsu_vals, width, label="Otsu + Pixel Density", color="#94a3b8")
    ax.set_ylabel("Score (0 - 1)")
    ax.set_title("AI416 CV Evaluation: MobileNetV3-Small vs Classical Otsu Baseline")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 1.12)
    ax.legend()
    ax.bar_label(b1, fmt="%.2f", padding=3, fontsize=8)
    ax.bar_label(b2, fmt="%.2f", padding=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def evaluate_models(data_dir: Path, model_path: Path, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    test_dir = data_dir / "test"

    test_tfms = transforms.Compose(
        [
            transforms.Resize((96, 96)),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )
    test_ds = datasets.ImageFolder(test_dir, transform=test_tfms)
    test_loader = DataLoader(test_ds, batch_size=64, shuffle=False, num_workers=0)
    class_names = list(test_ds.classes)

    model, model_classes, device = _load_omr_model(str(model_path))
    assert model_classes == class_names, f"Mismatch classes {model_classes} vs {class_names}"

    # 1. MobileNetV3-Small evaluation
    y_true: list[int] = []
    y_pred_mb: list[int] = []
    t0 = time.perf_counter()
    with torch.no_grad():
        for imgs, labels in test_loader:
            logits = model(imgs.to(device))
            preds = logits.argmax(dim=1).cpu().tolist()
            y_true.extend(labels.tolist())
            y_pred_mb.extend(preds)
    mb_total_ms = (time.perf_counter() - t0) * 1000.0

    # 2. Otsu + Pixel Density Baseline evaluation on exact same sample paths
    y_pred_otsu: list[int] = []
    class_to_idx = test_ds.class_to_idx
    t1 = time.perf_counter()
    for img_path, _ in test_ds.samples:
        bgr = cv2.imread(img_path, cv2.IMREAD_COLOR)
        pred_cls = predict_otsu_baseline(bgr)
        y_pred_otsu.append(class_to_idx[pred_cls])
    otsu_total_ms = (time.perf_counter() - t1) * 1000.0

    def _summarize(preds: list[int], total_ms: float) -> dict:
        acc = float(accuracy_score(y_true, preds))
        macro_f1 = float(f1_score(y_true, preds, average="macro"))
        prec, rec, f1, sup = precision_recall_fscore_support(y_true, preds, labels=list(range(len(class_names))))
        per_cls = {
            cls: {
                "precision": round(float(prec[i]), 4),
                "recall": round(float(rec[i]), 4),
                "f1": round(float(f1[i]), 4),
                "support": int(sup[i]),
            }
            for i, cls in enumerate(class_names)
        }
        return {
            "accuracy": round(acc, 4),
            "macro_f1": round(macro_f1, 4),
            "avg_ms_per_image": round(total_ms / max(1, len(y_true)), 4),
            "per_class": per_cls,
        }

    metrics = {
        "test_samples": len(y_true),
        "classes": class_names,
        "mobilenetv3": _summarize(y_pred_mb, mb_total_ms),
        "otsu_baseline": _summarize(y_pred_otsu, otsu_total_ms),
    }

    with (output_dir / "comparison_metrics.json").open("w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    report_mb = classification_report(y_true, y_pred_mb, target_names=class_names, digits=4)
    report_otsu = classification_report(y_true, y_pred_otsu, target_names=class_names, digits=4)
    report_text = (
        "=== MobileNetV3-Small Classification Report ===\n"
        + report_mb
        + "\n=== Otsu + Pixel Density Baseline Report ===\n"
        + report_otsu
    )
    (output_dir / "classification_report.txt").write_text(report_text, encoding="utf-8")

    cm_mb = confusion_matrix(y_true, y_pred_mb)
    cm_otsu = confusion_matrix(y_true, y_pred_otsu)
    _save_confusion_matrix(
        cm_mb,
        class_names,
        "Confusion Matrix: MobileNetV3-Small",
        output_dir / "confusion_matrix_mobilenetv3.png",
    )
    _save_confusion_matrix(
        cm_otsu,
        class_names,
        "Confusion Matrix: Otsu + Pixel Density Baseline",
        output_dir / "confusion_matrix_otsu_baseline.png",
    )
    _save_comparison_chart(metrics, output_dir / "model_comparison_bar.png")

    print(f"Evaluation artifacts saved to: {output_dir.resolve()}")
    print(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    service_root = Path(__file__).resolve().parents[3]
    repo_root = Path(__file__).resolve().parents[5]
    parser = argparse.ArgumentParser(description="Evaluate MobileNetV3-Small vs Otsu baseline")
    parser.add_argument("--data-dir", default=str(service_root / "datasets" / "cv_omr_synth"))
    parser.add_argument("--model-path", default=str(service_root / "models" / "omr_mobilenetv3_v1.pt"))
    parser.add_argument("--output-dir", default=str(repo_root / "docs" / "konversi" / "ai416_cv_eval"))
    args = parser.parse_args()

    evaluate_models(
        data_dir=Path(args.data_dir),
        model_path=Path(args.model_path),
        output_dir=Path(args.output_dir),
    )
