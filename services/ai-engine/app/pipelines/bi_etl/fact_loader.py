from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dw_orm import (
    DimInstitution,
    DimMaterial,
    DimMentor,
    DimStudent,
    DimWeek,
    FactWeeklyMentoring,
)
from app.models.orm import (
    MentoringGroup,
    Student,
    StudentWeeklyProgress,
    WeeklyMaterial,
    YaumiyahDetail,
    YaumiyahItem,
    YaumiyahSubmission,
)

_SENTIMENT_SCORE_MAP = {
    "positif": 1,
    "netral": 0,
    "butuh_perhatian": -1,
}


def load_weekly_facts(db: Session) -> dict[str, int]:
    """Load ONLY mentor-verified Yaumiyah & Progress data into dw.fact_weekly_mentoring."""
    now = datetime.now(timezone.utc)

    dim_institutions = {
        di.institution_id: di for di in db.scalars(select(DimInstitution)).all()
    }
    dim_students = {
        ds.student_id: ds
        for ds in db.scalars(select(DimStudent).where(DimStudent.is_current.is_(True))).all()
    }
    dim_weeks = {dw.week_id: dw for dw in db.scalars(select(DimWeek)).all()}
    dim_mentors = {dm.mentor_id: dm for dm in db.scalars(select(DimMentor)).all()}
    dim_materials = {dmat.material_id: dmat for dmat in db.scalars(select(DimMaterial)).all()}

    students_by_id = {s.id: s for s in db.scalars(select(Student)).all()}
    groups_by_id = {g.id: g for g in db.scalars(select(MentoringGroup)).all()}
    items_by_id = {it.id: it for it in db.scalars(select(YaumiyahItem)).all()}

    materials_by_key: dict[tuple[uuid.UUID, str], WeeklyMaterial] = {}
    for mat in db.scalars(select(WeeklyMaterial).order_by(WeeklyMaterial.created_at.desc())).all():
        materials_by_key.setdefault((mat.week_id, mat.grade_level), mat)

    verified_subs = {
        (sub.student_id, sub.week_id): sub
        for sub in db.scalars(
            select(YaumiyahSubmission).where(YaumiyahSubmission.status == "verified")
        ).all()
    }
    verified_prog = {
        (p.student_id, p.week_id): p
        for p in db.scalars(
            select(StudentWeeklyProgress).where(StudentWeeklyProgress.status == "verified")
        ).all()
    }

    keys = sorted(set(verified_subs.keys()) | set(verified_prog.keys()), key=lambda k: (str(k[1]), str(k[0])))
    facts_upserted = 0

    for student_id, week_id in keys:
        dim_st = dim_students.get(student_id)
        dim_wk = dim_weeks.get(week_id)
        st_obj = students_by_id.get(student_id)
        if dim_st is None or dim_wk is None or st_obj is None:
            continue

        grp = groups_by_id.get(st_obj.group_id) if st_obj.group_id else None
        dim_mentor = dim_mentors.get(grp.mentor_id) if (grp and grp.mentor_id) else None
        if dim_mentor is None:
            continue

        mat_obj = materials_by_key.get((week_id, grp.grade_level)) if grp else None
        dim_mat = dim_materials.get(mat_obj.id) if mat_obj else None

        sub = verified_subs.get((student_id, week_id))
        prog = verified_prog.get((student_id, week_id))

        # Compute yaumiyah_completion_pct and mandatory_prayer_pct from verified details
        yaumiyah_pct = 0.0
        mandatory_pct = 0.0
        if sub is not None:
            details = db.scalars(
                select(YaumiyahDetail).where(YaumiyahDetail.submission_id == sub.id)
            ).all()
            if details:
                done_total = sum(1 for d in details if d.final_status == "done")
                yaumiyah_pct = round((done_total / len(details)) * 100.0, 2)

                wajib_details = [
                    d
                    for d in details
                    if items_by_id.get(d.item_id) and items_by_id[d.item_id].category == "wajib"
                ]
                if wajib_details:
                    wajib_done = sum(1 for d in wajib_details if d.final_status == "done")
                    mandatory_pct = round((wajib_done / len(wajib_details)) * 100.0, 2)

        comp_score = prog.comprehension_score if prog else None
        attendance_flag = 1 if (prog is None or prog.attendance == "hadir") else 0
        sentiment_score = _SENTIMENT_SCORE_MAP.get(prog.sentiment, 0) if prog else None
        gap = (
            round((float(comp_score) * 20.0) - yaumiyah_pct, 2)
            if comp_score is not None
            else None
        )

        existing_fact = db.scalar(
            select(FactWeeklyMentoring)
            .join(DimStudent, FactWeeklyMentoring.student_sk == DimStudent.student_sk)
            .where(
                DimStudent.student_id == student_id,
                FactWeeklyMentoring.week_sk == dim_wk.week_sk,
            )
            .order_by(FactWeeklyMentoring.fact_id.desc())
        )
        dim_inst = dim_institutions.get(st_obj.institution_id)
        if existing_fact is None:
            db.add(
                FactWeeklyMentoring(
                    institution_sk=dim_inst.institution_sk if dim_inst else None,
                    student_sk=dim_st.student_sk,
                    mentor_sk=dim_mentor.mentor_sk,
                    week_sk=dim_wk.week_sk,
                    material_sk=dim_mat.material_sk if dim_mat else None,
                    yaumiyah_completion_pct=yaumiyah_pct,
                    mandatory_prayer_pct=mandatory_pct,
                    comprehension_score=comp_score,
                    cognitive_behavioral_gap=gap,
                    attendance_flag=attendance_flag,
                    sentiment_score=sentiment_score,
                    loaded_at=now,
                )
            )
        else:
            existing_fact.institution_sk = dim_inst.institution_sk if dim_inst else None
            existing_fact.mentor_sk = dim_mentor.mentor_sk
            existing_fact.material_sk = dim_mat.material_sk if dim_mat else None
            existing_fact.yaumiyah_completion_pct = yaumiyah_pct
            existing_fact.mandatory_prayer_pct = mandatory_pct
            existing_fact.comprehension_score = comp_score
            existing_fact.cognitive_behavioral_gap = gap
            existing_fact.attendance_flag = attendance_flag
            existing_fact.sentiment_score = sentiment_score
            existing_fact.loaded_at = now
        facts_upserted += 1

    db.commit()
    return {"facts_upserted": facts_upserted}
