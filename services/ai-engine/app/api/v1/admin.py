from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.orm import (
    AcademicWeek,
    MentoringGroup,
    MentoringSession,
    Student,
    User,
    WeeklyMaterial,
)
from app.schemas.mentoring import (
    AttendanceRecordOut,
    GroupOut,
    MaterialCreate,
    MaterialOut,
    StudentOut,
    WeekOut,
)

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/weeks", response_model=list[WeekOut])
def list_weeks(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "mentor")),
) -> list[WeekOut]:
    weeks = db.scalars(select(AcademicWeek).order_by(AcademicWeek.week_number.asc())).all()
    return [WeekOut.model_validate(w) for w in weeks]


@router.get("/materials", response_model=list[MaterialOut])
def list_materials(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah")),
) -> list[MaterialOut]:
    rows = db.execute(
        select(WeeklyMaterial, AcademicWeek.week_number)
        .join(AcademicWeek, WeeklyMaterial.week_id == AcademicWeek.id)
        .order_by(AcademicWeek.week_number.asc(), WeeklyMaterial.grade_level.asc())
    ).all()
    return [
        MaterialOut(
            id=mat.id,
            week_id=mat.week_id,
            week_number=week_num,
            grade_level=mat.grade_level,
            title=mat.title,
            key_objectives=mat.key_objectives,
            file_url=mat.file_url,
            created_at=mat.created_at,
        )
        for mat, week_num in rows
    ]


@router.post("/materials", response_model=MaterialOut, status_code=status.HTTP_201_CREATED)
def create_material(
    payload: MaterialCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin_sekolah")),
) -> MaterialOut:
    week = db.scalar(select(AcademicWeek).where(AcademicWeek.id == payload.week_id))
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    material = WeeklyMaterial(
        week_id=payload.week_id,
        grade_level=payload.grade_level,
        title=payload.title,
        key_objectives=payload.key_objectives,
        file_url=payload.file_url,
        uploaded_by=current_user.id,
    )
    db.add(material)
    db.commit()
    db.refresh(material)

    return MaterialOut(
        id=material.id,
        week_id=material.week_id,
        week_number=week.week_number,
        grade_level=material.grade_level,
        title=material.title,
        key_objectives=material.key_objectives,
        file_url=material.file_url,
        created_at=material.created_at,
    )


@router.get("/attendance", response_model=list[AttendanceRecordOut])
def list_mentor_attendance(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah")),
) -> list[AttendanceRecordOut]:
    rows = db.execute(
        select(MentoringSession, MentoringGroup, AcademicWeek, User)
        .join(MentoringGroup, MentoringSession.group_id == MentoringGroup.id)
        .join(AcademicWeek, MentoringSession.week_id == AcademicWeek.id)
        .join(User, MentoringSession.mentor_id == User.id)
        .order_by(AcademicWeek.week_number.desc(), MentoringSession.session_date.desc())
    ).all()

    return [
        AttendanceRecordOut(
            session_id=session.id,
            week_id=week.id,
            week_number=week.week_number,
            group_id=group.id,
            group_name=group.name,
            grade_level=group.grade_level,
            mentor_id=mentor.id,
            mentor_name=mentor.full_name,
            session_date=session.session_date,
            location_note=session.location_note,
            mentor_present=session.mentor_present,
            report_status=session.report_status,
        )
        for session, group, week, mentor in rows
    ]


@router.get("/groups", response_model=list[GroupOut])
def list_groups_with_students(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah")),
) -> list[GroupOut]:
    groups = db.scalars(select(MentoringGroup).order_by(MentoringGroup.grade_level.asc())).all()
    result: list[GroupOut] = []
    for group in groups:
        mentor = db.scalar(select(User).where(User.id == group.mentor_id)) if group.mentor_id else None
        students = db.scalars(
            select(Student)
            .where(Student.group_id == group.id, Student.is_active.is_(True))
            .order_by(Student.nis.asc())
        ).all()
        result.append(
            GroupOut(
                id=group.id,
                name=group.name,
                grade_level=group.grade_level,
                academic_year=group.academic_year,
                mentor_id=group.mentor_id,
                mentor_name=mentor.full_name if mentor else None,
                students=[
                    StudentOut(
                        id=s.id,
                        nis=s.nis,
                        full_name=s.full_name,
                        aliases=list(s.aliases or []),
                        group_id=s.group_id,
                    )
                    for s in students
                ],
            )
        )
    return result
