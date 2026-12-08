import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.orm import AcademicWeek, MentoringGroup, Student, User
from app.utils.pdf_gen import (
    YaumiyahStudentSheetData,
    YaumiyahWeekSheetData,
    generate_group_yaumiyah_pdf,
    generate_yaumiyah_pdf,
)

router = APIRouter(prefix="/templates", tags=["Templates"])


def _format_week(week: AcademicWeek) -> YaumiyahWeekSheetData:
    date_range = f"{week.start_date.strftime('%d %b')} - {week.end_date.strftime('%d %b %Y')}"
    return YaumiyahWeekSheetData(
        week_id=str(week.id),
        academic_year=week.academic_year,
        week_number=week.week_number,
        date_range_label=date_range,
    )


@router.get("/yaumiyah/{student_id}/{week_id}/pdf")
def download_student_yaumiyah_pdf(
    student_id: uuid.UUID,
    week_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin_sekolah", "mentor")),
) -> Response:
    student = db.scalar(select(Student).where(Student.id == student_id, Student.is_active.is_(True)))
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Siswa tidak ditemukan")

    week = db.scalar(select(AcademicWeek).where(AcademicWeek.id == week_id))
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    group = db.scalar(select(MentoringGroup).where(MentoringGroup.id == student.group_id)) if student.group_id else None
    if current_user.role == "mentor" and group and group.mentor_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan kelompok binaan Anda")

    sheet_student = YaumiyahStudentSheetData(
        student_id=str(student.id),
        student_name=student.full_name,
        nis=student.nis,
        group_name=group.name if group else "-",
        grade_level=group.grade_level if group else "-",
    )
    pdf_bytes = generate_yaumiyah_pdf(sheet_student, _format_week(week))
    filename = f"yaumiyah_{student.nis}_pekan_{week.week_number}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/yaumiyah/group/{group_id}/{week_id}/pdf")
def download_group_yaumiyah_pdf(
    group_id: uuid.UUID,
    week_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin_sekolah", "mentor")),
) -> Response:
    group = db.scalar(select(MentoringGroup).where(MentoringGroup.id == group_id))
    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kelompok tidak ditemukan")

    if current_user.role == "mentor" and group.mentor_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan kelompok binaan Anda")

    week = db.scalar(select(AcademicWeek).where(AcademicWeek.id == week_id))
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    students = db.scalars(
        select(Student)
        .where(Student.group_id == group_id, Student.is_active.is_(True))
        .order_by(Student.nis.asc())
    ).all()
    if not students:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Belum ada siswa pada kelompok ini")

    sheet_students = [
        YaumiyahStudentSheetData(
            student_id=str(s.id),
            student_name=s.full_name,
            nis=s.nis,
            group_name=group.name,
            grade_level=group.grade_level,
        )
        for s in students
    ]
    pdf_bytes = generate_group_yaumiyah_pdf(sheet_students, _format_week(week))
    safe_grade = group.grade_level.replace(" ", "_")
    filename = f"yaumiyah_{safe_grade}_pekan_{week.week_number}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
