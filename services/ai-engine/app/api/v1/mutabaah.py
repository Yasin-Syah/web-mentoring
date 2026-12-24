from datetime import date, datetime, timezone
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import load_omr_layout
from app.core.database import SessionLocal, get_db
from app.core.security import require_roles, resolve_institution_id
from app.models.orm import (
    AcademicWeek,
    AiEvaluationLog,
    Institution,
    MentoringGroup,
    Student,
    User,
    YaumiyahDetail,
    YaumiyahItem,
    YaumiyahSubmission,
)
from app.pipelines.bi_etl import sync_dw
from app.schemas.mentoring import (
    MentorDailyMutabaahRequest,
    MyMutabaahInstitutionOut,
    MyMutabaahOut,
    StudentDailyMutabaahRequest,
    StudentOut,
    WeekOut,
    YaumiyahCellItem,
    YaumiyahItemOut,
)

router = APIRouter(tags=["Mutaba'ah Web"])


def _run_sync_dw_task() -> None:
    with SessionLocal() as db:
        sync_dw(db)


def _ensure_web_mutabaah_enabled(db: Session, inst_id: uuid.UUID) -> Institution:
    inst = db.scalar(select(Institution).where(Institution.id == inst_id))
    if inst is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instansi tidak ditemukan")
    if (inst.yaumiyah_mode or "paper") not in ("web_daily", "hybrid"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Mode mutaba'ah web belum diaktifkan oleh admin instansi Anda.",
        )
    return inst


def _build_cells_list(
    db: Session,
    items: list[YaumiyahItem],
    days: list[str],
    submission: YaumiyahSubmission | None,
) -> list[YaumiyahCellItem]:
    details_by_key: dict[tuple[int, int], YaumiyahDetail] = {}
    if submission is not None:
        details = db.scalars(
            select(YaumiyahDetail).where(YaumiyahDetail.submission_id == submission.id)
        ).all()
        details_by_key = {(d.item_id, d.day_of_week): d for d in details}

    cells: list[YaumiyahCellItem] = []
    for item in items:
        for day_idx, day_label in enumerate(days, start=1):
            detail = details_by_key.get((item.id, day_idx))
            if detail is not None:
                cells.append(
                    YaumiyahCellItem(
                        item_code=item.code,
                        item_label=item.label,
                        day_index=day_idx,
                        day_label=day_label,
                        ai_status=detail.ai_status,
                        ai_confidence=detail.ai_confidence,
                        final_status=detail.final_status,
                    )
                )
            else:
                cells.append(
                    YaumiyahCellItem(
                        item_code=item.code,
                        item_label=item.label,
                        day_index=day_idx,
                        day_label=day_label,
                        ai_status="missed",
                        ai_confidence=1.0,
                        final_status="missed",
                    )
                )
    return cells


def _upsert_submission_and_cells(
    db: Session,
    student_id: uuid.UUID,
    week_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    source_tag: str,
    updates_map: dict[tuple[str, int], str],
) -> tuple[YaumiyahSubmission, list[YaumiyahDetail]]:
    items = db.scalars(select(YaumiyahItem).order_by(YaumiyahItem.sort_order.asc())).all()
    items_by_code = {it.code: it for it in items}

    submission = db.scalar(
        select(YaumiyahSubmission).where(
            YaumiyahSubmission.student_id == student_id,
            YaumiyahSubmission.week_id == week_id,
        )
    )
    if submission is None:
        submission = YaumiyahSubmission(
            student_id=student_id,
            week_id=week_id,
            uploaded_by=actor_user_id,
            image_url="web_daily",
            status="needs_review",
            raw_ai_payload={"source": source_tag},
        )
        db.add(submission)
        db.flush()

    existing_details = db.scalars(
        select(YaumiyahDetail).where(YaumiyahDetail.submission_id == submission.id)
    ).all()
    details_by_key = {(d.item_id, d.day_of_week): d for d in existing_details}

    all_details: list[YaumiyahDetail] = []
    for item in items:
        for day_idx in range(1, 8):
            key = (item.id, day_idx)
            detail = details_by_key.get(key)
            new_status = updates_map.get((item.code, day_idx))
            if detail is None:
                status_val = new_status if new_status is not None else "missed"
                detail = YaumiyahDetail(
                    submission_id=submission.id,
                    item_id=item.id,
                    day_of_week=day_idx,
                    ai_status=status_val,
                    ai_confidence=1.0,
                    final_status=status_val,
                )
                db.add(detail)
                details_by_key[key] = detail
            elif new_status is not None:
                if source_tag == "web_daily_student":
                    detail.ai_status = new_status
                    detail.ai_confidence = 1.0
                detail.final_status = new_status
            all_details.append(detail)

    unknown_codes = [code for code, _ in updates_map.keys() if code not in items_by_code]
    if unknown_codes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Kode amalan tidak dikenal: {', '.join(sorted(set(unknown_codes)))}",
        )

    db.flush()
    return submission, all_details


@router.get("/mutabaah/my", response_model=MyMutabaahOut)
def get_my_mutabaah(
    week_id: uuid.UUID | None = Query(default=None),
    student_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("wali_siswa")),
) -> MyMutabaahOut:
    if current_user.institution_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun belum terhubung dengan instansi mana pun",
        )
    inst = db.scalar(select(Institution).where(Institution.id == current_user.institution_id))
    if inst is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instansi tidak ditemukan")

    students = db.scalars(
        select(Student)
        .where(
            Student.institution_id == inst.id,
            Student.guardian_user_id == current_user.id,
            Student.is_active.is_(True),
        )
        .order_by(Student.full_name.asc())
    ).all()

    weeks = db.scalars(
        select(AcademicWeek)
        .where(AcademicWeek.institution_id == inst.id)
        .order_by(AcademicWeek.academic_year.desc(), AcademicWeek.week_number.asc())
    ).all()

    layout = load_omr_layout()
    days: list[str] = list(layout["grid"]["days"])
    items = db.scalars(select(YaumiyahItem).order_by(YaumiyahItem.sort_order.asc())).all()

    selected_student: Student | None = None
    if student_id is not None:
        selected_student = next((s for s in students if s.id == student_id), None)
        if selected_student is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Anda tidak memiliki akses ke data siswa tersebut",
            )
    elif students:
        selected_student = students[0]

    selected_week: AcademicWeek | None = None
    if week_id is not None:
        selected_week = next((w for w in weeks if w.id == week_id), None)
        if selected_week is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pekan akademik tidak ditemukan",
            )
    elif weeks:
        today = date.today()
        selected_week = next(
            (w for w in weeks if w.start_date <= today <= w.end_date),
            weeks[-1],
        )

    submission: YaumiyahSubmission | None = None
    if selected_student is not None and selected_week is not None:
        submission = db.scalar(
            select(YaumiyahSubmission).where(
                YaumiyahSubmission.student_id == selected_student.id,
                YaumiyahSubmission.week_id == selected_week.id,
            )
        )

    cells = _build_cells_list(db, items, days, submission)

    return MyMutabaahOut(
        institution=MyMutabaahInstitutionOut(
            id=inst.id,
            name=inst.name,
            type=inst.type,
            yaumiyah_mode=inst.yaumiyah_mode or "paper",
        ),
        students=[StudentOut.model_validate(s) for s in students],
        selected_student_id=selected_student.id if selected_student else None,
        weeks=[WeekOut.model_validate(w) for w in weeks],
        selected_week=WeekOut.model_validate(selected_week) if selected_week else None,
        items=[
            YaumiyahItemOut(
                code=it.code,
                label=it.label,
                category=it.category,
                sort_order=it.sort_order,
            )
            for it in items
        ],
        days=days,
        submission_id=submission.id if submission else None,
        submission_status=submission.status if submission else "not_submitted",
        cells=cells,
    )


@router.put("/mutabaah/my/daily")
def save_my_daily_mutabaah(
    payload: StudentDailyMutabaahRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("wali_siswa")),
) -> dict:
    if current_user.institution_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun belum terhubung dengan instansi mana pun",
        )
    inst = _ensure_web_mutabaah_enabled(db, current_user.institution_id)

    student = db.scalar(
        select(Student).where(
            Student.id == payload.student_id,
            Student.institution_id == inst.id,
        )
    )
    if student is None or student.guardian_user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Anda tidak memiliki akses untuk mengisi mutaba'ah siswa ini",
        )

    week = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.id == payload.week_id,
            AcademicWeek.institution_id == inst.id,
        )
    )
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    updates_map = {(it.item_code, payload.day_index): it.status for it in payload.items}
    submission, _ = _upsert_submission_and_cells(
        db=db,
        student_id=student.id,
        week_id=week.id,
        actor_user_id=current_user.id,
        source_tag="web_daily_student",
        updates_map=updates_map,
    )
    # Never auto-verify from student/wali side (per AGENTS.md)
    submission.status = "needs_review"
    submission.raw_ai_payload = {
        **(submission.raw_ai_payload if isinstance(submission.raw_ai_payload, dict) else {}),
        "source": "web_daily_student",
        "last_day_updated": payload.day_index,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    db.commit()
    db.refresh(submission)

    done_count = sum(1 for it in payload.items if it.status == "done")
    return {
        "submission_id": str(submission.id),
        "status": submission.status,
        "day_index": payload.day_index,
        "done_count": done_count,
        "total_items": len(payload.items),
    }


@router.put("/mentor/mutabaah/daily")
def save_mentor_daily_mutabaah(
    payload: MentorDailyMutabaahRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> dict:
    _ensure_web_mutabaah_enabled(db, inst_id)

    student = db.scalar(
        select(Student).where(
            Student.id == payload.student_id,
            Student.institution_id == inst_id,
        )
    )
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Siswa tidak ditemukan")

    if current_user.role == "mentor":
        if student.group_id is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan siswa binaan Anda")
        grp = db.scalar(select(MentoringGroup).where(MentoringGroup.id == student.group_id))
        if grp is None or grp.mentor_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan siswa binaan Anda")

    week = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.id == payload.week_id,
            AcademicWeek.institution_id == inst_id,
        )
    )
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    updates_map = {(c.item_code, c.day_index): c.final_status for c in payload.cells}
    submission, all_details = _upsert_submission_and_cells(
        db=db,
        student_id=student.id,
        week_id=week.id,
        actor_user_id=current_user.id,
        source_tag="web_daily_mentor",
        updates_map=updates_map,
    )

    items_by_id = {it.id: it for it in db.scalars(select(YaumiyahItem)).all()}

    if payload.auto_verify:
        raw_before = submission.raw_ai_payload if isinstance(submission.raw_ai_payload, dict) else {}
        if not raw_before:
            raw_before = {"source": "web_daily_mentor"}
        submission.status = "verified"
        submission.verified_at = datetime.now(timezone.utc)
        verified_cells_log = [
            {
                "item_code": items_by_id[d.item_id].code,
                "day_index": d.day_of_week,
                "final_status": d.final_status,
            }
            for d in all_details
            if d.item_id in items_by_id
        ]
        db.add(
            AiEvaluationLog(
                module="web_daily",
                reference_id=submission.id,
                raw_ai_output=raw_before,
                human_verified_output={"cells": verified_cells_log},
                latency_ms=0,
            )
        )
        db.commit()
        background_tasks.add_task(_run_sync_dw_task)
    else:
        submission.status = "needs_review"
        db.commit()

    return {
        "submission_id": str(submission.id),
        "status": submission.status,
        "updated_cells": len(updates_map),
    }
