import math
import random
from typing import Any

import numpy as np

ARCHETYPES = [
    "konsisten_tinggi",
    "progresif_menanjak",
    "fluktuatif_musiman",
    "penurunan_bertahap",
    "terdampak_absensi",
]

RISK_LABELS = ["Stabil", "Waspada", "Risiko Penurunan"]


def assign_risk_label(current_pct: float, next_pct: float) -> int:
    """0=Stabil, 1=Waspada, 2=Risiko Penurunan."""
    drop = current_pct - next_pct
    if next_pct < 55.0 or drop >= 10.0:
        return 2
    if next_pct < 72.0 or drop >= 5.0:
        return 1
    return 0


def simulate_pedagogical_trajectories(
    num_students: int = 300,
    num_weeks: int = 16,
    seed: int = 42,
) -> dict[str, list[dict[str, Any]]]:
    """
    Generate synthetic 300 students x 16 weeks dataset across 5 behavioral archetypes
    with strict student-level 70/15/15 split (no temporal/student leakage).
    """
    rng = np.random.default_rng(seed)
    py_rng = random.Random(seed)

    student_ids = [f"sim_stu_{i:03d}" for i in range(num_students)]
    py_rng.shuffle(student_ids)

    n_train = int(num_students * 0.70)
    n_val = int(num_students * 0.15)
    split_map: dict[str, str] = {}
    for idx, sid in enumerate(student_ids):
        if idx < n_train:
            split_map[sid] = "train"
        elif idx < n_train + n_val:
            split_map[sid] = "val"
        else:
            split_map[sid] = "test"

    splits: dict[str, list[dict[str, Any]]] = {"train": [], "val": [], "test": []}

    for idx, sid in enumerate(sorted(student_ids)):
        archetype = ARCHETYPES[idx % len(ARCHETYPES)]
        records: list[dict[str, Any]] = []
        base_comp = float(rng.uniform(3.2, 4.6))

        for w in range(1, num_weeks + 1):
            t_norm = (w - 1) / max(1, num_weeks - 1)
            attendance = 1
            noise = float(rng.normal(0.0, 3.2))

            if archetype == "konsisten_tinggi":
                yaumiyah = float(rng.uniform(82.0, 93.0)) + noise * 0.7
                comp = int(np.clip(round(base_comp + rng.normal(0.3, 0.4)), 3, 5))
                sentiment = 1 if yaumiyah >= 80 else 0
            elif archetype == "progresif_menanjak":
                yaumiyah = 55.0 + 34.0 * t_norm + noise
                comp = int(np.clip(round(2.6 + 2.1 * t_norm + rng.normal(0, 0.35)), 1, 5))
                sentiment = 1 if t_norm > 0.45 else 0
            elif archetype == "fluktuatif_musiman":
                yaumiyah = 72.0 + 14.0 * math.sin(2.0 * math.pi * w / 5.0) + noise
                comp = int(np.clip(round(3.5 + 0.8 * math.sin(2.0 * math.pi * w / 5.0)), 2, 5))
                sentiment = 1 if yaumiyah >= 76 else (0 if yaumiyah >= 62 else -1)
            elif archetype == "penurunan_bertahap":
                yaumiyah = 84.0 - 38.0 * (t_norm ** 1.15) + noise
                comp = int(np.clip(round(4.3 - 1.8 * t_norm + rng.normal(0, 0.3)), 1, 5))
                sentiment = -1 if t_norm > 0.45 else 0
            else:  # terdampak_absensi
                absent_prob = 0.28 if w >= 5 else 0.10
                attendance = 0 if rng.random() < absent_prob else 1
                prev_val = records[-1]["yaumiyah_completion_pct"] if records else 76.0
                if attendance == 0:
                    yaumiyah = max(25.0, prev_val - float(rng.uniform(14.0, 22.0)))
                    comp = None
                    sentiment = -1
                else:
                    yaumiyah = min(86.0, prev_val + float(rng.uniform(2.0, 6.0)) + noise)
                    comp = int(np.clip(round(3.2 + rng.normal(0, 0.5)), 2, 5))
                    sentiment = 0 if yaumiyah >= 65 else -1

            yaumiyah = float(np.clip(yaumiyah, 10.0, 100.0))
            mandatory_prayer = float(np.clip(yaumiyah + float(rng.uniform(3.0, 10.0)), 15.0, 100.0))
            gap = round((float(comp) * 20.0) - yaumiyah, 2) if comp is not None else 0.0

            records.append(
                {
                    "student_id": sid,
                    "archetype": archetype,
                    "week_number": w,
                    "yaumiyah_completion_pct": round(yaumiyah, 2),
                    "mandatory_prayer_pct": round(mandatory_prayer, 2),
                    "comprehension_score": comp,
                    "cognitive_behavioral_gap": gap,
                    "attendance_flag": attendance,
                    "sentiment_score": sentiment,
                }
            )

        splits[split_map[sid]].extend(records)

    return splits
