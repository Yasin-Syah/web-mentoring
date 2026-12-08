import argparse
import math
from pathlib import Path
import random

import cv2
import numpy as np

CLASSES = ["done", "missed", "ambiguous"]
IMG_SIZE = 96


def create_paper_background(size: int = IMG_SIZE) -> np.ndarray:
    """Membuat tekstur kertas realistis dengan warna hangat/dingin & noise halus."""
    base_val = random.randint(215, 250)
    tint = np.array(
        [
            random.randint(-8, 8),
            random.randint(-5, 5),
            random.randint(-8, 10),
        ],
        dtype=np.int16,
    )
    bg = np.full((size, size, 3), base_val, dtype=np.int16) + tint
    noise = np.random.normal(0, random.uniform(2.0, 6.0), (size, size, 3))
    bg = np.clip(bg + noise, 0, 255).astype(np.uint8)

    # Simulasi garis tipis sisa border atau bayangan tulisan dari balik kertas (20% kasus)
    if random.random() < 0.2:
        ghost_color = (base_val - random.randint(8, 18),) * 3
        cv2.line(bg, (random.randint(0, size), 0), (random.randint(0, size), size), ghost_color, 1)
    return bg


def random_ink_color() -> tuple[int, int, int]:
    """Variasi warna tinta pulpen hitam, biru, dan grafit pensil."""
    ink_type = random.choice(["black_pen", "blue_pen", "pencil"])
    if ink_type == "black_pen":
        v = random.randint(15, 65)
        return (v, v, v)
    if ink_type == "blue_pen":
        return (random.randint(110, 180), random.randint(30, 70), random.randint(15, 45))
    v = random.randint(95, 155)
    return (v, v, v)


def draw_done_mark(img: np.ndarray) -> np.ndarray:
    """Menggambar variasi tanda terlaksana: centang, silang, arsir, atau bulatan."""
    mark_type = random.choice(["check", "check", "cross", "fill", "circle"])
    color = random_ink_color()
    thickness = random.randint(2, 5)
    cx = IMG_SIZE // 2 + random.randint(-10, 10)
    cy = IMG_SIZE // 2 + random.randint(-10, 10)

    if mark_type == "check":
        p1 = (cx - random.randint(18, 28), cy + random.randint(-2, 8))
        p2 = (cx - random.randint(2, 8), cy + random.randint(14, 24))
        p3 = (cx + random.randint(20, 32), cy - random.randint(18, 30))
        cv2.line(img, p1, p2, color, thickness, cv2.LINE_AA)
        cv2.line(img, p2, p3, color, thickness, cv2.LINE_AA)
    elif mark_type == "cross":
        r = random.randint(18, 28)
        cv2.line(img, (cx - r, cy - r), (cx + r, cy + r), color, thickness, cv2.LINE_AA)
        cv2.line(img, (cx + r, cy - r), (cx - r, cy + r), color, thickness, cv2.LINE_AA)
    elif mark_type == "fill":
        for _ in range(random.randint(4, 8)):
            p1 = (cx + random.randint(-24, -8), cy + random.randint(-22, 22))
            p2 = (cx + random.randint(8, 24), cy + random.randint(-22, 22))
            cv2.line(img, p1, p2, color, thickness, cv2.LINE_AA)
    else:
        r = random.randint(16, 26)
        cv2.circle(img, (cx, cy), r, color, thickness, cv2.LINE_AA)
    return img


def draw_missed_noise(img: np.ndarray) -> np.ndarray:
    """Sel kosong dengan sedikit debu, noda kecil, atau titik sangat kecil."""
    if random.random() < 0.25:
        for _ in range(random.randint(1, 4)):
            x, y = random.randint(5, IMG_SIZE - 5), random.randint(5, IMG_SIZE - 5)
            cv2.circle(img, (x, y), random.randint(1, 2), random_ink_color(), -1)
    return img


def draw_ambiguous_mark(img: np.ndarray) -> np.ndarray:
    """Coretan ralat (tipe-x/coret balik), bekas hapus pensil, atau goresan tak jelas."""
    amb_type = random.choice(["scribble_cancel", "faint_erased", "half_mark"])
    color = random_ink_color()

    if amb_type == "scribble_cancel":
        img = draw_done_mark(img)
        for _ in range(random.randint(5, 10)):
            p1 = (random.randint(10, 30), random.randint(20, 75))
            p2 = (random.randint(65, 86), random.randint(20, 75))
            cv2.line(img, p1, p2, color, random.randint(2, 4), cv2.LINE_AA)
    elif amb_type == "faint_erased":
        overlay = img.copy()
        overlay = draw_done_mark(overlay)
        alpha = random.uniform(0.18, 0.35)
        img = cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)
        img = cv2.GaussianBlur(img, (5, 5), 0)
    else:
        p1 = (random.randint(15, 45), random.randint(35, 60))
        p2 = (p1[0] + random.randint(12, 22), p1[1] + random.randint(-8, 8))
        cv2.line(img, p1, p2, color, random.randint(1, 2), cv2.LINE_AA)
    return img


def apply_outdoor_augmentations(img: np.ndarray) -> np.ndarray:
    """Simulasi kondisi lapangan Sekolah Alam: bayangan daun, blur kamera HP, dan kompresi."""
    out = img.astype(np.float32)

    if random.random() < 0.7:
        angle = random.uniform(0, 2 * math.pi)
        x = np.linspace(-1, 1, IMG_SIZE)
        y = np.linspace(-1, 1, IMG_SIZE)
        xx, yy = np.meshgrid(x, y)
        grad = xx * math.cos(angle) + yy * math.sin(angle)
        shadow_strength = random.uniform(0.55, 0.88)
        mask = np.clip((grad + 1.0) / 2.0, 0, 1)
        factor = shadow_strength + (1.0 - shadow_strength) * mask
        out *= factor[:, :, np.newaxis]

    out *= random.uniform(0.82, 1.12)
    out = np.clip(out, 0, 255).astype(np.uint8)

    if random.random() < 0.4:
        k = random.choice([3, 5])
        out = cv2.GaussianBlur(out, (k, k), random.uniform(0.4, 1.2))

    if random.random() < 0.5:
        q = random.randint(45, 85)
        _, enc = cv2.imencode(".jpg", out, [int(cv2.IMWRITE_JPEG_QUALITY), q])
        out = cv2.imdecode(enc, cv2.IMREAD_COLOR)

    return out


def generate_dataset(output_dir: str | Path, samples_per_class: dict[str, int], seed: int = 42) -> Path:
    random.seed(seed)
    np.random.seed(seed)
    base_path = Path(output_dir)
    for split, count in samples_per_class.items():
        for cls in CLASSES:
            cls_dir = base_path / split / cls
            cls_dir.mkdir(parents=True, exist_ok=True)
            for i in range(count):
                img = create_paper_background()
                if cls == "done":
                    img = draw_done_mark(img)
                elif cls == "missed":
                    img = draw_missed_noise(img)
                else:
                    img = draw_ambiguous_mark(img)
                img = apply_outdoor_augmentations(img)
                cv2.imwrite(str(cls_dir / f"{cls}_{i:05d}.jpg"), img)
    print(f"Dataset sintetis selesai dibuat di: {base_path.resolve()}")
    return base_path


if __name__ == "__main__":
    service_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description="Generate synthetic 3-class OMR outdoor dataset")
    parser.add_argument("--output-dir", default=str(service_root / "datasets" / "cv_omr_synth"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    generate_dataset(
        output_dir=args.output_dir,
        samples_per_class={"train": 1500, "val": 300, "test": 300},
        seed=args.seed,
    )
