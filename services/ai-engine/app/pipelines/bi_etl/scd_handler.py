from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dw_orm import DimInstitution, DimMaterial, DimMentor, DimStudent, DimWeek
from app.models.orm import AcademicWeek, Institution, MentoringGroup, Student, User, WeeklyMaterial


def sync_dimensions(db: Session) -> dict[str, int]:
    """Synchronize dw.dim_institution, dw.dim_week, dw.dim_mentor, dw.dim_material, and SCD Type 2 dw.dim_student."""
    now = datetime.now(timezone.utc)
    institutions_synced = 0
    weeks_synced = 0
    mentors_synced = 0
    materials_synced = 0
    students_inserted = 0
    students_scd2_versioned = 0

    # 0. dw.dim_institution
    for inst in db.scalars(select(Institution)).all():
        dim_inst = db.scalar(select(DimInstitution).where(DimInstitution.institution_id == inst.id))
        if dim_inst is None:
            db.add(
                DimInstitution(
                    institution_id=inst.id,
                    code=inst.code,
                    name=inst.name,
                    type=inst.type,
                    city=inst.city,
                )
            )
        else:
            dim_inst.code = inst.code
            dim_inst.name = inst.name
            dim_inst.type = inst.type
            dim_inst.city = inst.city
        institutions_synced += 1

    # 1. dw.dim_week
    for w in db.scalars(select(AcademicWeek)).all():
        dim_w = db.scalar(select(DimWeek).where(DimWeek.week_id == w.id))
        if dim_w is None:
            db.add(
                DimWeek(
                    week_id=w.id,
                    institution_id=w.institution_id,
                    academic_year=w.academic_year,
                    week_number=w.week_number,
                    start_date=w.start_date,
                    end_date=w.end_date,
                )
            )
        else:
            dim_w.institution_id = w.institution_id
            dim_w.academic_year = w.academic_year
            dim_w.week_number = w.week_number
            dim_w.start_date = w.start_date
            dim_w.end_date = w.end_date
        weeks_synced += 1

    # 2. dw.dim_mentor
    for u in db.scalars(select(User).where(User.role == "mentor")).all():
        dim_m = db.scalar(select(DimMentor).where(DimMentor.mentor_id == u.id))
        if dim_m is None:
            db.add(
                DimMentor(
                    mentor_id=u.id,
                    institution_id=u.institution_id,
                    full_name=u.full_name,
                )
            )
        else:
            dim_m.institution_id = u.institution_id
            dim_m.full_name = u.full_name
        mentors_synced += 1

    # 3. dw.dim_material
    for mat in db.scalars(select(WeeklyMaterial)).all():
        dim_mat = db.scalar(select(DimMaterial).where(DimMaterial.material_id == mat.id))
        if dim_mat is None:
            db.add(
                DimMaterial(
                    material_id=mat.id,
                    institution_id=mat.institution_id,
                    grade_level=mat.grade_level,
                    title=mat.title,
                )
            )
        else:
            dim_mat.institution_id = mat.institution_id
            dim_mat.grade_level = mat.grade_level
            dim_mat.title = mat.title
        materials_synced += 1

    # 4. dw.dim_student (SCD Type 2 tracking group_name & grade_level changes)
    groups_by_id = {g.id: g for g in db.scalars(select(MentoringGroup)).all()}
    for st in db.scalars(select(Student).where(Student.is_active.is_(True))).all():
        grp = groups_by_id.get(st.group_id) if st.group_id else None
        group_name = grp.name if grp else "Belum Dikelompokkan"
        grade_level = grp.grade_level if grp else "UMUM"

        current_dim = db.scalar(
            select(DimStudent).where(
                DimStudent.student_id == st.id,
                DimStudent.is_current.is_(True),
            )
        )
        if current_dim is None:
            db.add(
                DimStudent(
                    student_id=st.id,
                    institution_id=st.institution_id,
                    nis=st.nis,
                    full_name=st.full_name,
                    grade_level=grade_level,
                    group_name=group_name,
                    effective_from=now,
                    effective_to=None,
                    is_current=True,
                )
            )
            students_inserted += 1
        elif (
            current_dim.group_name != group_name
            or current_dim.grade_level != grade_level
            or current_dim.full_name != st.full_name
            or current_dim.nis != st.nis
            or current_dim.institution_id != st.institution_id
        ):
            # SCD Type 2: close old version and insert new active version
            current_dim.is_current = False
            current_dim.effective_to = now
            db.add(
                DimStudent(
                    student_id=st.id,
                    institution_id=st.institution_id,
                    nis=st.nis,
                    full_name=st.full_name,
                    grade_level=grade_level,
                    group_name=group_name,
                    effective_from=now,
                    effective_to=None,
                    is_current=True,
                )
            )
            students_scd2_versioned += 1

    db.commit()
    return {
        "dim_institutions": institutions_synced,
        "dim_weeks": weeks_synced,
        "dim_mentors": mentors_synced,
        "dim_materials": materials_synced,
        "dim_students_new": students_inserted,
        "dim_students_scd2_versioned": students_scd2_versioned,
    }
