from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import load_omr_layout
from app.core.database import get_db
from app.core.security import require_roles, resolve_institution_id
from app.models.orm import (
    AcademicWeek,
    AiJob,
    Institution,
    MentoringGroup,
    MentoringSession,
    Student,
    StudentWeeklyProgress,
    User,
    WeeklyMaterial,
    YaumiyahDetail,
    YaumiyahItem,
    YaumiyahSubmission,
)
from app.schemas.mentoring import (
    GroupOut,
    MaterialOut,
    MentorAttendanceUpdate,
    MentorSessionDetailOut,
    StudentOut,
    StudentProgressOut,
    SubmissionSummaryOut,
    WeekOut,
    YaumiyahCellItem,
)

router = APIRouter(prefix="/mentor", tags=["Mentor"])


def _resolve_mentor_group(
    db: Session,
    current_user: User,
    inst_id: uuid.UUID,
    group_id: uuid.UUID | None,
) -> MentoringGroup:
    if group_id is not None:
        group = db.scalar(
            select(MentoringGroup).where(
                MentoringGroup.id == group_id,
                MentoringGroup.institution_id == inst_id,
            )
        )
        if group is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kelompok tidak ditemukan")
        if current_user.role == "mentor" and group.mentor_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan kelompok binaan Anda")
        return group

    if current_user.role == "mentor":
        group = db.scalar(
            select(MentoringGroup).where(
                MentoringGroup.mentor_id == current_user.id,
                MentoringGroup.institution_id == inst_id,
            )
        )
    else:
        group = db.scalar(
            select(MentoringGroup)
            .where(MentoringGroup.institution_id == inst_id)
            .order_by(MentoringGroup.grade_level.asc(), MentoringGroup.name.asc())
        )

    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kelompok mentoring tidak ditemukan")
    return group


@router.get("/weeks", response_model=list[WeekOut])
def get_mentor_weeks(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> list[WeekOut]:
    weeks = db.scalars(
        select(AcademicWeek)
        .where(AcademicWeek.institution_id == inst_id)
        .order_by(AcademicWeek.academic_year.desc(), AcademicWeek.week_number.asc())
    ).all()
    return [WeekOut.model_validate(w) for w in weeks]


@router.get("/sessions/{week_id}", response_model=MentorSessionDetailOut)
def get_mentor_session(
    week_id: uuid.UUID,
    group_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> MentorSessionDetailOut:
    week = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.id == week_id,
            AcademicWeek.institution_id == inst_id,
        )
    )
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    inst = db.scalar(select(Institution).where(Institution.id == inst_id))
    yaumiyah_mode = (inst.yaumiyah_mode if inst else None) or "paper"

    group = _resolve_mentor_group(db, current_user, inst_id, group_id)
    mentor_user = db.scalar(select(User).where(User.id == group.mentor_id)) if group.mentor_id else None

    students = db.scalars(
        select(Student)
        .where(Student.group_id == group.id, Student.is_active.is_(True))
        .order_by(Student.nis.asc())
    ).all()

    material = db.scalar(
        select(WeeklyMaterial)
        .where(
            WeeklyMaterial.institution_id == inst_id,
            WeeklyMaterial.week_id == week.id,
            WeeklyMaterial.grade_level == group.grade_level,
        )
        .order_by(WeeklyMaterial.created_at.desc())
    )

    session = db.scalar(
        select(MentoringSession).where(
            MentoringSession.group_id == group.id,
            MentoringSession.week_id == week.id,
        )
    )

    layout = load_omr_layout()
    days: list[str] = layout["grid"]["days"]
    items_by_id = {item.id: item for item in db.scalars(select(YaumiyahItem).order_by(YaumiyahItem.sort_order.asc())).all()}

    student_ids = [s.id for s in students]
    submissions_out: list[SubmissionSummaryOut] = []
    if student_ids:
        submissions = db.scalars(
            select(YaumiyahSubmission).where(
                YaumiyahSubmission.week_id == week.id,
                YaumiyahSubmission.student_id.in_(student_ids),
            )
        ).all()
        for sub in submissions:
            details = db.scalars(
                select(YaumiyahDetail).where(YaumiyahDetail.submission_id == sub.id)
            ).all()
            cells: list[YaumiyahCellItem] = []
            for d in details:
                item = items_by_id.get(d.item_id)
                if item is None:
                    continue
                day_label = days[d.day_of_week - 1] if 1 <= d.day_of_week <= len(days) else str(d.day_of_week)
                cells.append(
                    YaumiyahCellItem(
                        item_code=item.code,
                        item_label=item.label,
                        day_index=d.day_of_week,
                        day_label=day_label,
                        ai_status=d.ai_status,
                        ai_confidence=d.ai_confidence,
                        final_status=d.final_status,
                    )
                )
            submissions_out.append(
                SubmissionSummaryOut(
                    id=sub.id,
                    student_id=sub.student_id,
                    week_id=sub.week_id,
                    status=sub.status,
                    warped_image_url=sub.warped_image_url,
                    cells=cells,
                )
            )

    progress_by_student: dict[uuid.UUID, StudentWeeklyProgress] = {}
    if student_ids:
        progress_rows = db.scalars(
            select(StudentWeeklyProgress).where(
                StudentWeeklyProgress.week_id == week.id,
                StudentWeeklyProgress.student_id.in_(student_ids),
            )
        ).all()
        progress_by_student = {p.student_id: p for p in progress_rows}

    latest_nlp_job = (
        db.scalar(
            select(AiJob)
            .where(
                AiJob.job_type == "nlp_report",
                AiJob.reference_id == session.id,
                AiJob.status == "needs_review",
            )
            .order_by(AiJob.created_at.desc())
        )
        if session is not None
        else None
    )

    session_summary: str | None = None
    ai_cards_by_sid: dict[str, dict] = {}
    ai_ambiguous_cards: list[dict] = []
    if latest_nlp_job and isinstance(latest_nlp_job.result, dict):
        session_summary = latest_nlp_job.result.get("session_summary")
        for c in latest_nlp_job.result.get("students", []):
            if c.get("student_id"):
                ai_cards_by_sid[str(c["student_id"])] = c
            elif c.get("ambiguous_entity"):
                ai_ambiguous_cards.append(c)

    progress_out: list[StudentProgressOut] = []
    for c in ai_ambiguous_cards:
        progress_out.append(
            StudentProgressOut(
                student_id=None,
                student_name=c.get("mentioned_name") or "Nama Ambigu",
                nis="-",
                mentioned_name=c.get("mentioned_name"),
                mentioned_in_report=True,
                attendance=c.get("attendance", "hadir"),
                comprehension_score=c.get("comprehension_score"),
                attitude_notes=c.get("attitude_notes", ""),
                sentiment=c.get("sentiment", "netral"),
                ambiguous_entity=True,
                candidate_student_ids=list(c.get("candidate_student_ids") or []),
                evidence_quote=c.get("evidence_quote", ""),
                status="needs_review",
            )
        )

    for s in students:
        p = progress_by_student.get(s.id)
        ai_meta = ai_cards_by_sid.get(str(s.id), {})
        if p:
            progress_out.append(
                StudentProgressOut(
                    id=p.id,
                    student_id=s.id,
                    student_name=s.full_name,
                    nis=s.nis,
                    mentioned_name=ai_meta.get("mentioned_name", s.full_name),
                    mentioned_in_report=bool(ai_meta.get("mentioned_in_report", True)),
                    attendance=p.attendance,
                    comprehension_score=p.comprehension_score,
                    attitude_notes=p.attitude_notes,
                    sentiment=p.sentiment,
                    ambiguous_entity=p.ambiguous_entity,
                    candidate_student_ids=list(ai_meta.get("candidate_student_ids") or []),
                    evidence_quote=str(ai_meta.get("evidence_quote") or ""),
                    status=p.status,
                )
            )
        else:
            progress_out.append(
                StudentProgressOut(
                    student_id=s.id,
                    student_name=s.full_name,
                    nis=s.nis,
                    mentioned_name=s.full_name,
                    mentioned_in_report=False,
                    attendance="hadir",
                    comprehension_score=None,
                    attitude_notes="",
                    sentiment="netral",
                    ambiguous_entity=False,
                    candidate_student_ids=[],
                    evidence_quote="",
                    status="pending",
                )
            )

    return MentorSessionDetailOut(
        week=WeekOut.model_validate(week),
        group=GroupOut(
            id=group.id,
            name=group.name,
            grade_level=group.grade_level,
            academic_year=group.academic_year,
            mentor_id=group.mentor_id,
            mentor_name=mentor_user.full_name if mentor_user else None,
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
        ),
        material=MaterialOut(
            id=material.id,
            week_id=material.week_id,
            week_number=week.week_number,
            grade_level=material.grade_level,
            title=material.title,
            key_objectives=material.key_objectives,
            file_url=material.file_url,
            created_at=material.created_at,
        )
        if material
        else None,
        yaumiyah_mode=yaumiyah_mode,
        session_id=session.id if session else None,
        mentor_present=session.mentor_present if session else True,
        location_note=session.location_note if session else "",
        report_status=session.report_status if session else "not_submitted",
        audio_file_url=session.audio_file_url if session else None,
        transcript_text=session.transcript_text if session else None,
        session_summary=session_summary,
        submissions=submissions_out,
        student_progress=progress_out,
    )


@router.post("/sessions/{week_id}/attendance")
def upsert_mentor_attendance(
    week_id: uuid.UUID,
    payload: MentorAttendanceUpdate,
    group_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> dict:
    week = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.id == week_id,
            AcademicWeek.institution_id == inst_id,
        )
    )
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    inst = db.scalar(select(Institution).where(Institution.id == inst_id))
    yaumiyah_mode = (inst.yaumiyah_mode if inst else None) or "paper"

    group = _resolve_mentor_group(db, current_user, inst_id, group_id)
    session = db.scalar(
        select(MentoringSession).where(
            MentoringSession.group_id == group.id,
            MentoringSession.week_id == week.id,
        )
    )
    now = payload.session_date or datetime.now(timezone.utc)
    if session is None:
        session = MentoringSession(
            group_id=group.id,
            week_id=week.id,
            mentor_id=group.mentor_id or current_user.id,
            session_date=now,
            location_note=payload.location_note,
            mentor_present=payload.mentor_present,
            report_status="queued",
        )
        db.add(session)
    else:
        session.mentor_present = payload.mentor_present
        session.location_note = payload.location_note
        session.session_date = now

    db.commit()
    db.refresh(session)
    return {
        "session_id": str(session.id),
        "mentor_present": session.mentor_present,
        "location_note": session.location_note,
        "message": "Absensi sesi mentor berhasil disimpan",
    }
