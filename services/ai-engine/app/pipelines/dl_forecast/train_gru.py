import argparse
from pathlib import Path

import numpy as np
from sklearn.utils.class_weight import compute_class_weight
import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.utils.data import DataLoader, TensorDataset

from app.pipelines.dl_forecast.feature_store import (
    NUM_FEATURES,
    WINDOW_SIZE,
    build_windows_from_records,
)
from app.pipelines.dl_forecast.model import MultiTaskMentoringGRU
from app.pipelines.dl_forecast.simulator import RISK_LABELS, simulate_pedagogical_trajectories


def train_multitask_gru(
    output_path: Path,
    epochs: int = 45,
    batch_size: int = 64,
    lr: float = 1e-3,
    patience: int = 8,
    seed: int = 42,
) -> Path:
    torch.manual_seed(seed)
    np.random.seed(seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    splits = simulate_pedagogical_trajectories(num_students=300, num_weeks=16, seed=seed)

    X_train, y_reg_train, y_cls_train, _ = build_windows_from_records(splits["train"])
    X_val, y_reg_val, y_cls_val, _ = build_windows_from_records(splits["val"])

    classes_arr = np.array([0, 1, 2])
    weights_np = compute_class_weight(class_weight="balanced", classes=classes_arr, y=y_cls_train)
    class_weights = torch.tensor(weights_np, dtype=torch.float32, device=device)

    train_ds = TensorDataset(
        torch.from_numpy(X_train),
        torch.from_numpy(y_reg_train),
        torch.from_numpy(y_cls_train),
    )
    val_ds = TensorDataset(
        torch.from_numpy(X_val),
        torch.from_numpy(y_reg_val),
        torch.from_numpy(y_cls_val),
    )
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)

    model = MultiTaskMentoringGRU(input_dim=NUM_FEATURES, hidden_dim=32, dropout=0.3).to(device)
    reg_criterion = nn.HuberLoss(delta=0.1)
    cls_criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = AdamW(model.parameters(), lr=lr, weight_decay=1e-4)

    history: dict[str, list[float]] = {
        "train_loss": [],
        "val_loss": [],
        "val_mae_pct": [],
    }

    best_val_loss = float("inf")
    best_state = None
    best_epoch = 0
    epochs_without_improve = 0

    for epoch in range(1, epochs + 1):
        model.train()
        running_train_loss = 0.0
        for bx, by_reg, by_cls in train_loader:
            bx, by_reg, by_cls = bx.to(device), by_reg.to(device), by_cls.to(device)
            optimizer.zero_grad()
            pred_pct, risk_logits, _ = model(bx)
            loss = reg_criterion(pred_pct, by_reg) + 0.5 * cls_criterion(risk_logits, by_cls)
            loss.backward()
            optimizer.step()
            running_train_loss += loss.item() * bx.size(0)

        model.eval()
        running_val_loss = 0.0
        val_abs_err = 0.0
        with torch.no_grad():
            for bx, by_reg, by_cls in val_loader:
                bx, by_reg, by_cls = bx.to(device), by_reg.to(device), by_cls.to(device)
                pred_pct, risk_logits, _ = model(bx)
                loss = reg_criterion(pred_pct, by_reg) + 0.5 * cls_criterion(risk_logits, by_cls)
                running_val_loss += loss.item() * bx.size(0)
                val_abs_err += torch.abs(pred_pct - by_reg).sum().item() * 100.0

        train_loss = running_train_loss / len(train_ds)
        val_loss = running_val_loss / len(val_ds)
        val_mae_pct = val_abs_err / len(val_ds)

        history["train_loss"].append(round(train_loss, 5))
        history["val_loss"].append(round(val_loss, 5))
        history["val_mae_pct"].append(round(val_mae_pct, 3))

        if val_loss < best_val_loss - 1e-4:
            best_val_loss = val_loss
            best_epoch = epoch
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            epochs_without_improve = 0
        else:
            epochs_without_improve += 1

        if epoch % 5 == 0 or epoch == 1 or epochs_without_improve >= patience:
            print(
                f"Epoch {epoch:02d}/{epochs} | train_loss={train_loss:.4f} "
                f"| val_loss={val_loss:.4f} | val_mae={val_mae_pct:.2f}%"
            )
        if epochs_without_improve >= patience:
            print(f"Early stopping at epoch {epoch} (best epoch={best_epoch})")
            break

    output_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "model_state_dict": best_state or model.state_dict(),
            "risk_labels": RISK_LABELS,
            "window_size": WINDOW_SIZE,
            "input_dim": NUM_FEATURES,
            "hidden_dim": 32,
            "best_val_loss": best_val_loss,
            "best_epoch": best_epoch,
            "history": history,
        },
        output_path,
    )
    print(f"Best MultiTaskMentoringGRU saved to: {output_path.resolve()}")
    return output_path


if __name__ == "__main__":
    service_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description="Train Multi-Task GRU forecasting model")
    parser.add_argument("--output", default=str(service_root / "models" / "multitask_gru_v1.pt"))
    parser.add_argument("--epochs", type=int, default=45)
    args = parser.parse_args()
    train_multitask_gru(output_path=Path(args.output), epochs=args.epochs)
