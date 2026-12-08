from collections import defaultdict
from typing import Any, Sequence
import uuid

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dw_orm import DimStudent, DimWeek, FactWeeklyMentoring
from app.pipelines.dl_forecast.simulator import assign_risk_label

WINDOW_SIZE = 6
NUM_FEATURES = 7


def _row_to_feature_vec(row: dict[str, Any]) -> np.ndarray:
    """
    Encode one week into 7 normalized features:
      0: yaumiyah_completion_pct / 100.0         [0, 1]
      1: mandatory_prayer_pct / 100.0            [0, 1]
      2: comprehension_score / 5.0 (0.6 default) [0, 1]
      3: (cognitive_behavioral_gap + 100) / 200  [0, 1]
      4: attendance_flag                         {0, 1}
      5: (sentiment_score + 1) / 2.0             {0, 0.5, 1}
      6: mask_flag                               1.0 (real step)
    """
    yaumiyah = float(row.get("yaumiyah_completion_pct") or 0.0) / 100.0
    prayer = float(row.get("mandatory_prayer_pct") or 0.0) / 100.0
    comp_raw = row.get("comprehension_score")
    comp = (float(comp_raw) / 5.0) if comp_raw is not None else 0.6
    gap_raw = row.get("cognitive_behavioral_gap")
    gap = ((float(gap_raw) + 100.0) / 200.0) if gap_raw is not None else 0.5
    att = float(row.get("attendance_flag") if row.get("attendance_flag") is not None else 1)
    sent_raw = row.get("sentiment_score")
    sent = ((float(sent_raw) + 1.0) / 2.0) if sent_raw is not None else 0.5

    return np.array(
        [
            np.clip(yaumiyah, 0.0, 1.0),
            np.clip(prayer, 0.0, 1.0),
            np.clip(comp, 0.0, 1.0),
            np.clip(gap, 0.0, 1.0),
            np.clip(att, 0.0, 1.0),
            np.clip(sent, 0.0, 1.0),
            1.0,
        ],
        dtype=np.float32,
    )


def pad_left_window(feature_rows: Sequence[np.ndarray], window_size: int = WINDOW_SIZE) -> np.ndarray:
    """Take up to last `window_size` rows and left zero-pad (mask_flag=0.0)."""
    recent = list(feature_rows[-window_size:])
    pad_len = window_size - len(recent)
    if pad_len > 0:
        padding = [np.zeros(NUM_FEATURES, dtype=np.float32) for _ in range(pad_len)]
        seq = padding + recent
    else:
        seq = recent
    return np.stack(seq, axis=0)


def build_windows_from_records(
    records: Sequence[dict[str, Any]],
    window_size: int = WINDOW_SIZE,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """Convert simulated or exported weekly rows into sliding windows (X, y_reg, y_cls, meta)."""
    by_student: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_student[str(r["student_id"])].append(r)

    x_list: list[np.ndarray] = []
    y_reg_list: list[float] = []
    y_cls_list: list[int] = []
    meta_list: list[dict[str, Any]] = []

    for sid, rows in sorted(by_student.items()):
        rows_sorted = sorted(rows, key=lambda item: int(item["week_number"]))
        feat_vecs = [_row_to_feature_vec(r) for r in rows_sorted]

        for t_idx in range(len(rows_sorted) - 1):
            history = feat_vecs[: t_idx + 1]
            window = pad_left_window(history, window_size=window_size)
            curr_pct = float(rows_sorted[t_idx]["yaumiyah_completion_pct"])
            next_pct = float(rows_sorted[t_idx + 1]["yaumiyah_completion_pct"])
            risk_cls = assign_risk_label(curr_pct, next_pct)

            x_list.append(window)
            y_reg_list.append(next_pct / 100.0)
            y_cls_list.append(risk_cls)
            meta_list.append(
                {
                    "student_id": sid,
                    "week_number": rows_sorted[t_idx]["week_number"],
                    "current_pct": curr_pct,
                    "next_pct": next_pct,
                    "archetype": rows_sorted[t_idx].get("archetype", ""),
                }
            )

    return (
        np.stack(x_list, axis=0).astype(np.float32),
        np.array(y_reg_list, dtype=np.float32),
        np.array(y_cls_list, dtype=np.int64),
        meta_list,
    )


def build_all_student_windows_from_dw(
    db: Session,
    window_size: int = WINDOW_SIZE,
) -> list[dict[str, Any]]:
    """Read student histories from dw.fact_weekly_mentoring and build inference windows."""
    rows = db.execute(
        select(FactWeeklyMentoring, DimStudent, DimWeek)
        .join(DimStudent, FactWeeklyMentoring.student_sk == DimStudent.student_sk)
        .join(DimWeek, FactWeeklyMentoring.week_sk == DimWeek.week_sk)
        .order_by(DimStudent.student_id.asc(), DimWeek.week_number.asc())
    ).all()

    by_student: dict[uuid.UUID, list[tuple[FactWeeklyMentoring, DimStudent, DimWeek]]] = defaultdict(list)
    for fact, dim_st, dim_wk in rows:
        by_student[dim_st.student_id].append((fact, dim_st, dim_wk))

    outputs: list[dict[str, Any]] = []
    for student_id, entries in by_student.items():
        feat_vecs = [
            _row_to_feature_vec(
                {
                    "yaumiyah_completion_pct": fact.yaumiyah_completion_pct,
                    "mandatory_prayer_pct": fact.mandatory_prayer_pct,
                    "comprehension_score": fact.comprehension_score,
                    "cognitive_behavioral_gap": fact.cognitive_behavioral_gap,
                    "attendance_flag": fact.attendance_flag,
                    "sentiment_score": fact.sentiment_score,
                }
            )
            for fact, _, _ in entries
        ]
        window = pad_left_window(feat_vecs, window_size=window_size)
        latest_fact, latest_dim_st, latest_dim_wk = entries[-1]
        week_labels = [f"P{dim_wk.week_number}" for _, _, dim_wk in entries[-window_size:]]
        pad_count = window_size - len(week_labels)
        padded_labels = (["PAD"] * pad_count) + week_labels

        outputs.append(
            {
                "student_id": student_id,
                "latest_fact": latest_fact,
                "latest_dim_student": latest_dim_st,
                "latest_dim_week": latest_dim_wk,
                "window_x": window,
                "window_labels": padded_labels,
            }
        )
    return outputs


def build_student_window_from_dw(
    db: Session,
    student_id: uuid.UUID,
    window_size: int = WINDOW_SIZE,
) -> dict[str, Any] | None:
    for item in build_all_student_windows_from_dw(db, window_size=window_size):
        if item["student_id"] == student_id:
            return item
    return None
