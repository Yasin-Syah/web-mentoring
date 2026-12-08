import argparse
from pathlib import Path
import time

import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def build_mobilenet_v3_small(num_classes: int = 3, pretrained: bool = True) -> nn.Module:
    weights = models.MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
    model = models.mobilenet_v3_small(weights=weights)
    in_features = model.classifier[-1].in_features
    model.classifier[-1] = nn.Linear(in_features, num_classes)
    return model


def train_model(
    data_dir: Path,
    output_path: Path,
    epochs: int = 12,
    batch_size: int = 64,
    lr: float = 3e-4,
) -> Path:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train_tfms = transforms.Compose(
        [
            transforms.Resize((96, 96)),
            transforms.ColorJitter(brightness=0.15, contrast=0.15),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )
    val_tfms = transforms.Compose(
        [
            transforms.Resize((96, 96)),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )

    train_ds = datasets.ImageFolder(data_dir / "train", transform=train_tfms)
    val_ds = datasets.ImageFolder(data_dir / "val", transform=val_tfms)

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=0)

    model = build_mobilenet_v3_small(num_classes=len(train_ds.classes), pretrained=True).to(device)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)
    optimizer = AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = CosineAnnealingLR(optimizer, T_max=epochs)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    best_val_acc = -1.0

    print(f"Training MobileNetV3-Small on {device} | classes={train_ds.classes} | train={len(train_ds)} val={len(val_ds)}")

    for epoch in range(1, epochs + 1):
        t0 = time.perf_counter()
        model.train()
        train_loss = 0.0
        train_correct = 0
        for imgs, labels in train_loader:
            imgs, labels = imgs.to(device), labels.to(device)
            optimizer.zero_grad()
            logits = model(imgs)
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()

            train_loss += loss.item() * imgs.size(0)
            train_correct += (logits.argmax(dim=1) == labels).sum().item()

        scheduler.step()

        model.eval()
        val_correct = 0
        with torch.no_grad():
            for imgs, labels in val_loader:
                imgs, labels = imgs.to(device), labels.to(device)
                logits = model(imgs)
                val_correct += (logits.argmax(dim=1) == labels).sum().item()

        train_acc = train_correct / max(1, len(train_ds))
        val_acc = val_correct / max(1, len(val_ds))
        elapsed = time.perf_counter() - t0
        print(
            f"Epoch {epoch:02d}/{epochs} | loss={train_loss / len(train_ds):.4f} "
            f"| train_acc={train_acc:.4f} | val_acc={val_acc:.4f} | {elapsed:.1f}s"
        )

        if val_acc >= best_val_acc:
            best_val_acc = val_acc
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "classes": train_ds.classes,
                    "img_size": 96,
                    "val_acc": best_val_acc,
                    "epoch": epoch,
                },
                output_path,
            )

    print(f"Best model saved to {output_path.resolve()} (val_acc={best_val_acc:.4f})")
    return output_path


if __name__ == "__main__":
    service_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description="Train MobileNetV3-Small OMR cell classifier")
    parser.add_argument("--data-dir", default=str(service_root / "datasets" / "cv_omr_synth"))
    parser.add_argument("--output", default=str(service_root / "models" / "omr_mobilenetv3_v1.pt"))
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=3e-4)
    args = parser.parse_args()

    train_model(
        data_dir=Path(args.data_dir),
        output_path=Path(args.output),
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
    )
