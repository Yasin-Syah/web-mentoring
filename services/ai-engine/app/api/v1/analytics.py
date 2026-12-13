from collections import defaultdict
from typing import Any, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles, resolve_optional_institution_id
from app.models.dw_orm import (
    DimMaterial,
    DimMentor,
    DimStudent,
    DimWeek,
    FactWeeklyMentoring,
)
from app.models.orm import (
    MentoringGroup,
    MentoringSession,
    Student,
    StudentWeeklyProgress,
    User,
    YaumiyahDetail,
    YaumiyahItem,
    YaumiyahSubmission,
)
from app.pipelines.bi_etl import sync_dw
from app.pipelines.dl_forecast.feature_store import build_student_window_from_dw
from app.pipelines.dl_forecast.inference import predict_student_next_week

router = APIRouter(tags=["BI Analytics & ETL"])


@router.post("/etl/sync-dw")
def trigger_dw_sync(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "mentor", "master_admin")),
) -> dict[str, Any]:
    counts = sync_dw(db)
    return {"status": "ok", "synced": counts}


def _resolve_target_weeks(
    db: Session,
    week_id: Optional[uuid.UUID],
    inst_id: Optional[uuid.UUID] = None,
) -> tuple[DimWeek | None, DimWeek | None, list[DimWeek]]:
    stmt = select(DimWeek)
    if inst_id is not None:
        stmt = stmt.where(DimWeek.institution_id == inst_id)
    weeks = db.scalars(stmt.order_by(DimWeek.academic_year.desc(), DimWeek.week_number.asc())).all()
    if not weeks:
        return None, None, []

    if week_id is not None:
        target = next((w for w in weeks if w.week_id == week_id), None)
        if target is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan tidak ditemukan di Data Warehouse")
    else:
        fact_stmt = select(FactWeeklyMentoring.week_sk).join(
            DimStudent, FactWeeklyMentoring.student_sk == DimStudent.student_sk
        )
        if inst_id is not None:
            fact_stmt = fact_stmt.where(DimStudent.institution_id == inst_id)
        fact_week_sks = set(db.scalars(fact_stmt).all())
        weeks_with_facts = [w for w in weeks if w.week_sk in fact_week_sks]
        target = weeks_with_facts[-1] if weeks_with_facts else weeks[-1]

    idx = weeks.index(target)
    prev_week = weeks[idx - 1] if idx > 0 else None
    return target, prev_week, weeks


def _query_facts_for_week(
    db: Session,
    week_sk: int,
    grade_level: Optional[str],
    group_name: Optional[str],
    inst_id: Optional[uuid.UUID] = None,
):
    stmt = (
        select(FactWeeklyMentoring, DimStudent, DimMentor, DimWeek)
        .join(DimStudent, FactWeeklyMentoring.student_sk == DimStudent.student_sk)
        .join(DimMentor, FactWeeklyMentoring.mentor_sk == DimMentor.mentor_sk)
        .join(DimWeek, FactWeeklyMentoring.week_sk == DimWeek.week_sk)
        .where(FactWeeklyMentoring.week_sk == week_sk)
    )
    if inst_id is not None:
        stmt = stmt.where(DimStudent.institution_id == inst_id)
    if grade_level:
        stmt = stmt.where(DimStudent.grade_level == grade_level)
    if group_name:
        stmt = stmt.where(DimStudent.group_name == group_name)
    return db.execute(stmt).all()


def _compute_mentor_attendance_pct(
    db: Session,
    week_id: uuid.UUID,
    grade_level: Optional[str],
    group_name: Optional[str],
    inst_id: Optional[uuid.UUID] = None,
) -> float:
    stmt = (
        select(MentoringSession, MentoringGroup)
        .join(MentoringGroup, MentoringSession.group_id == MentoringGroup.id)
        .where(MentoringSession.week_id == week_id)
    )
    if inst_id is not None:
        stmt = stmt.where(MentoringGroup.institution_id == inst_id)
    if grade_level:
        stmt = stmt.where(MentoringGroup.grade_level == grade_level)
    if group_name:
        stmt = stmt.where(MentoringGroup.name == group_name)
    rows = db.execute(stmt).all()
    if not rows:
        return 0.0
    present = sum(1 for sess, _ in rows if sess.mentor_present)
    return round((present / len(rows)) * 100.0, 2)


def _classify_quadrant(comp_pct: float, yaumiyah_pct: float) -> str:
    if comp_pct >= 70.0 and yaumiyah_pct >= 70.0:
        return "Teladan"
    if comp_pct >= 70.0 and yaumiyah_pct < 70.0:
        return "Teoretis"
    if comp_pct < 70.0 and yaumiyah_pct >= 70.0:
        return "Praktisi"
    return "Prioritas Intervensi"


@router.get("/analytics/overview")
def get_analytics_overview(
    week_id: Optional[uuid.UUID] = Query(default=None),
    grade_level: Optional[str] = Query(default=None),
    group_name: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "mentor", "master_admin")),
    inst_id: Optional[uuid.UUID] = Depends(resolve_optional_institution_id),
) -> dict[str, Any]:
    target_week, prev_week, all_weeks = _resolve_target_weeks(db, week_id, inst_id)
    st_stmt = select(DimStudent).where(DimStudent.is_current.is_(True))
    if inst_id is not None:
        st_stmt = st_stmt.where(DimStudent.institution_id == inst_id)
    all_students = db.scalars(st_stmt).all()
    grade_levels = sorted({s.grade_level for s in all_students})
    groups = sorted({s.group_name for s in all_students})

    if target_week is None:
        return {
            "selected_week": None,
            "kpis": {
                "avg_yaumiyah_pct": 0.0,
                "delta_yaumiyah_pct": 0.0,
                "avg_mandatory_prayer_pct": 0.0,
                "delta_mandatory_prayer_pct": 0.0,
                "mentor_attendance_pct": 0.0,
                "delta_mentor_attendance_pct": 0.0,
                "at_risk_students_count": 0,
                "delta_at_risk_count": 0,
            },
            "filters": {"weeks": [], "grade_levels": grade_levels, "groups": groups},
            "early_warning": [],
        }

    curr_rows = _query_facts_for_week(db, target_week.week_sk, grade_level, group_name, inst_id)
    prev_rows = _query_facts_for_week(db, prev_week.week_sk, grade_level, group_name, inst_id) if prev_week else []

    def _agg(rows):
        if not rows:
            return 0.0, 0.0, 0
        avg_y = sum(f.yaumiyah_completion_pct for f, _, _, _ in rows) / len(rows)
        avg_p = sum(f.mandatory_prayer_pct for f, _, _, _ in rows) / len(rows)
        at_risk = sum(
            1
            for f, _, _, _ in rows
            if f.risk_category in {"Waspada", "Risiko Penurunan"} or f.yaumiyah_completion_pct < 65.0
        )
        return round(avg_y, 2), round(avg_p, 2), at_risk

    curr_y, curr_p, curr_risk = _agg(curr_rows)
    prev_y, prev_p, prev_risk = _agg(prev_rows)

    curr_mentor_att = _compute_mentor_attendance_pct(db, target_week.week_id, grade_level, group_name, inst_id)
    prev_mentor_att = (
        _compute_mentor_attendance_pct(db, prev_week.week_id, grade_level, group_name, inst_id)
        if prev_week
        else curr_mentor_att
    )

    early_warning = []
    for fact, dim_st, dim_mentor, _ in curr_rows:
        is_risk = (
            fact.risk_category in {"Waspada", "Risiko Penurunan"}
            or fact.yaumiyah_completion_pct < 70.0
        )
        if is_risk:
            early_warning.append(
                {
                    "student_id": str(dim_st.student_id),
                    "nis": dim_st.nis,
                    "full_name": dim_st.full_name,
                    "grade_level": dim_st.grade_level,
                    "group_name": dim_st.group_name,
                    "mentor_name": dim_mentor.full_name,
                    "yaumiyah_completion_pct": fact.yaumiyah_completion_pct,
                    "predicted_next_week_pct": fact.predicted_next_week_pct,
                    "risk_category": fact.risk_category or "Waspada",
                }
            )
    risk_order = {"Risiko Penurunan": 0, "Waspada": 1, "Stabil": 2}
    early_warning.sort(key=lambda r: (risk_order.get(r["risk_category"], 3), r["yaumiyah_completion_pct"]))

    return {
        "selected_week": {
            "week_id": str(target_week.week_id),
            "week_number": target_week.week_number,
            "academic_year": target_week.academic_year,
        },
        "kpis": {
            "avg_yaumiyah_pct": curr_y,
            "delta_yaumiyah_pct": round(curr_y - prev_y, 2) if prev_rows else 0.0,
            "avg_mandatory_prayer_pct": curr_p,
            "delta_mandatory_prayer_pct": round(curr_p - prev_p, 2) if prev_rows else 0.0,
            "mentor_attendance_pct": curr_mentor_att,
            "delta_mentor_attendance_pct": round(curr_mentor_att - prev_mentor_att, 2) if prev_week else 0.0,
            "at_risk_students_count": curr_risk,
            "delta_at_risk_count": (curr_risk - prev_risk) if prev_rows else 0,
        },
        "filters": {
            "weeks": [
                {
                    "week_id": str(w.week_id),
                    "week_number": w.week_number,
                    "academic_year": w.academic_year,
                    "start_date": str(w.start_date),
                    "end_date": str(w.end_date),
                }
                for w in all_weeks
            ],
            "grade_levels": grade_levels,
            "groups": groups,
        },
        "early_warning": early_warning,
    }


@router.get("/analytics/quadrant")
def get_analytics_quadrant(
    week_id: Optional[uuid.UUID] = Query(default=None),
    grade_level: Optional[str] = Query(default=None),
    group_name: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "mentor", "master_admin")),
    inst_id: Optional[uuid.UUID] = Depends(resolve_optional_institution_id),
) -> dict[str, Any]:
    target_week, _, _ = _resolve_target_weeks(db, week_id, inst_id)
    if target_week is None:
        return {"week_number": None, "points": []}

    rows = _query_facts_for_week(db, target_week.week_sk, grade_level, group_name, inst_id)
    points: list[dict[str, Any]] = []
    for fact, dim_st, dim_mentor, _ in rows:
        comp_score = fact.comprehension_score if fact.comprehension_score is not None else 3
        comp_pct = float(comp_score) * 20.0
        gap = (
            fact.cognitive_behavioral_gap
            if fact.cognitive_behavioral_gap is not None
            else round(comp_pct - fact.yaumiyah_completion_pct, 2)
        )
        points.append(
            {
                "student_id": str(dim_st.student_id),
                "nis": dim_st.nis,
                "full_name": dim_st.full_name,
                "grade_level": dim_st.grade_level,
                "group_name": dim_st.group_name,
                "mentor_name": dim_mentor.full_name,
                "comprehension_score": comp_score,
                "comprehension_pct": comp_pct,
                "yaumiyah_completion_pct": fact.yaumiyah_completion_pct,
                "cognitive_behavioral_gap": gap,
                "quadrant": _classify_quadrant(comp_pct, fact.yaumiyah_completion_pct),
                "risk_category": fact.risk_category or "Stabil",
                "predicted_next_week_pct": fact.predicted_next_week_pct,
            }
        )

    return {"week_number": target_week.week_number, "points": points}


@router.get("/analytics/trends")
def get_analytics_trends(
    week_id: Optional[uuid.UUID] = Query(default=None),
    grade_level: Optional[str] = Query(default=None),
    group_name: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "mentor", "master_admin")),
    inst_id: Optional[uuid.UUID] = Depends(resolve_optional_institution_id),
) -> dict[str, Any]:
    stmt = (
        select(FactWeeklyMentoring, DimStudent, DimWeek)
        .join(DimStudent, FactWeeklyMentoring.student_sk == DimStudent.student_sk)
        .join(DimWeek, FactWeeklyMentoring.week_sk == DimWeek.week_sk)
        .order_by(DimWeek.week_number.asc())
    )
    if inst_id is not None:
        stmt = stmt.where(DimStudent.institution_id == inst_id)
    if grade_level:
        stmt = stmt.where(DimStudent.grade_level == grade_level)
    if group_name:
        stmt = stmt.where(DimStudent.group_name == group_name)
    rows = db.execute(stmt).all()

    by_week: dict[int, list[FactWeeklyMentoring]] = defaultdict(list)
    for fact, _, dim_wk in rows:
        by_week[dim_wk.week_number].append(fact)

    weekly_trends = []
    for wk_num in sorted(by_week.keys()):
        facts = by_week[wk_num]
        avg_y = sum(f.yaumiyah_completion_pct for f in facts) / len(facts)
        avg_p = sum(f.mandatory_prayer_pct for f in facts) / len(facts)
        comp_vals = [float(f.comprehension_score) * 20.0 for f in facts if f.comprehension_score is not None]
        avg_c = (sum(comp_vals) / len(comp_vals)) if comp_vals else 0.0
        weekly_trends.append(
            {
                "week_number": wk_num,
                "label": f"Pekan {wk_num}",
                "avg_yaumiyah_pct": round(avg_y, 2),
                "avg_mandatory_prayer_pct": round(avg_p, 2),
                "avg_comprehension_pct": round(avg_c, 2),
            }
        )

    # Category breakdown from verified yaumiyah_details (filtered by week_id/grade/group)
    target_week, _, _ = _resolve_target_weeks(db, week_id, inst_id)
    cat_stmt = (
        select(YaumiyahDetail, YaumiyahItem, YaumiyahSubmission, Student, MentoringGroup)
        .join(YaumiyahItem, YaumiyahDetail.item_id == YaumiyahItem.id)
        .join(YaumiyahSubmission, YaumiyahDetail.submission_id == YaumiyahSubmission.id)
        .join(Student, YaumiyahSubmission.student_id == Student.id)
        .join(MentoringGroup, Student.group_id == MentoringGroup.id)
        .where(YaumiyahSubmission.status == "verified")
    )
    if inst_id is not None:
        cat_stmt = cat_stmt.where(MentoringGroup.institution_id == inst_id)
    if target_week is not None:
        cat_stmt = cat_stmt.where(YaumiyahSubmission.week_id == target_week.week_id)
    if grade_level:
        cat_stmt = cat_stmt.where(MentoringGroup.grade_level == grade_level)
    if group_name:
        cat_stmt = cat_stmt.where(MentoringGroup.name == group_name)

    cat_rows = db.execute(cat_stmt).all()
    cat_totals: dict[str, list[int]] = defaultdict(list)
    for detail, item, _, _, _ in cat_rows:
        cat_totals[item.category].append(1 if detail.final_status == "done" else 0)

    cat_labels = {
        "wajib": "Shalat Wajib",
        "sunnah": "Shalat Dhuha",
        "quran": "Al-Quran",
        "akhlak": "Adab & Akhlak",
    }
    category_breakdown = []
    for cat_key in ("wajib", "sunnah", "quran", "akhlak"):
        vals = cat_totals.get(cat_key, [])
        pct = round((sum(vals) / len(vals)) * 100.0, 2) if vals else 0.0
        category_breakdown.append(
            {
                "category": cat_key,
                "label": cat_labels[cat_key],
                "completion_pct": pct,
                "total_cells": len(vals),
            }
        )

    return {
        "weekly_trends": weekly_trends,
        "category_breakdown": category_breakdown,
    }


@router.get("/analytics/students/{student_id}")
def get_student_analytics(
    student_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "mentor", "master_admin")),
    inst_id: Optional[uuid.UUID] = Depends(resolve_optional_institution_id),
) -> dict[str, Any]:
    dim_student = db.scalar(
        select(DimStudent).where(
            DimStudent.student_id == student_id,
            DimStudent.is_current.is_(True),
        )
    )
    if dim_student is None or (inst_id is not None and dim_student.institution_id != inst_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profil peserta belum tersedia di Data Warehouse",
        )

    # Fetch all historical facts across SCD versions for this student_id
    rows = db.execute(
        select(FactWeeklyMentoring, DimWeek, DimMentor, DimMaterial)
        .join(DimStudent, FactWeeklyMentoring.student_sk == DimStudent.student_sk)
        .join(DimWeek, FactWeeklyMentoring.week_sk == DimWeek.week_sk)
        .join(DimMentor, FactWeeklyMentoring.mentor_sk == DimMentor.mentor_sk)
        .outerjoin(DimMaterial, FactWeeklyMentoring.material_sk == DimMaterial.material_sk)
        .where(DimStudent.student_id == student_id)
        .order_by(DimWeek.week_number.asc())
    ).all()

    prog_by_week = {
        p.week_id: p
        for p in db.scalars(
            select(StudentWeeklyProgress).where(
                StudentWeeklyProgress.student_id == student_id,
                StudentWeeklyProgress.status == "verified",
            )
        ).all()
    }

    history = []
    for fact, dim_wk, dim_mentor, dim_mat in rows:
        prog = prog_by_week.get(dim_wk.week_id)
        history.append(
            {
                "week_id": str(dim_wk.week_id),
                "week_number": dim_wk.week_number,
                "label": f"Pekan {dim_wk.week_number}",
                "yaumiyah_completion_pct": fact.yaumiyah_completion_pct,
                "mandatory_prayer_pct": fact.mandatory_prayer_pct,
                "comprehension_score": fact.comprehension_score,
                "cognitive_behavioral_gap": fact.cognitive_behavioral_gap,
                "attendance_flag": fact.attendance_flag,
                "sentiment": prog.sentiment if prog else "netral",
                "attitude_notes": prog.attitude_notes if prog else "",
                "material_title": dim_mat.title if dim_mat else None,
                "mentor_name": dim_mentor.full_name,
                "predicted_next_week_pct": fact.predicted_next_week_pct,
                "risk_category": fact.risk_category,
            }
        )

    latest = rows[-1][0] if rows else None
    predicted_next = latest.predicted_next_week_pct if latest else None
    risk_category = latest.risk_category if latest else None
    attention_items: list[dict[str, Any]] = []

    window_info = build_student_window_from_dw(db, student_id)
    if window_info is not None:
        try:
            pred_out = predict_student_next_week(window_info["window_x"])
            if predicted_next is None:
                predicted_next = pred_out["predicted_next_week_pct"]
            if risk_category is None:
                risk_category = pred_out["risk_category"]
            for lbl, w_val in zip(window_info["window_labels"], pred_out["attention_weights"]):
                if lbl != "PAD":
                    attention_items.append({"week": lbl, "weight": w_val})
        except FileNotFoundError:
            pass

    return {
        "student": {
            "student_id": str(dim_student.student_id),
            "nis": dim_student.nis,
            "full_name": dim_student.full_name,
            "grade_level": dim_student.grade_level,
            "group_name": dim_student.group_name,
        },
        "forecast": {
            "predicted_next_week_pct": predicted_next,
            "risk_category": risk_category or "Stabil",
            "next_week_number": (history[-1]["week_number"] + 1) if history else 1,
            "attention_weights": attention_items,
        },
        "history": history,
    }
