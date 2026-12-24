from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Optional
import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings, load_omr_layout
from app.core.database import SessionLocal, get_db
from app.core.security import require_roles, resolve_institution_id, resolve_optional_institution_id
from app.pipelines.bi_etl import sync_dw
from app.pipelines.cv_omr.pipeline import run_omr_pipeline
from app.pipelines.dl_forecast.inference import run_dl_forecast_for_dw
from app.pipelines.nlp_report.pipeline import run_nlp_report_pipeline
from app.models.orm import (
    AcademicWeek,
    AiEvaluationLog,
    AiJob,
    MentoringGroup,
    MentoringSession,
    Student,
    StudentWeeklyProgress,
    User,
    YaumiyahDetail,
    YaumiyahItem,
    YaumiyahSubmission,
)
from app.schemas.jobs import (
    JobAcceptedResponse,
    JobStatusOut,
    NlpVerifyRequest,
    OmrVerifyRequest,
)

router = APIRouter(tags=["Async AI Jobs"])


def _sanitize_error_message(exc: Exception) -> str:
    raw = str(exc)
    cleaned = re.sub(r"([?&]key=)[^&\s'\"]+", r"\1[REDACTED]", raw)
    cleaned = re.sub(r"AIza[0-9A-Za-z_-]{15,}", "[REDACTED]", cleaned)
    if "Service Unavailable" in cleaned and "sedang sibuk" not in cleaned:
        return "Layanan pemrosesan AI sedang sibuk sementara. Silakan kirim ulang dalam beberapa detik."
    return cleaned


def _run_omr_pipeline_task(job_id: uuid.UUID, submission_id: uuid.UUID) -> None:
    """Phase 2 CV OMR background task: release DB connection during CV inference."""
    with SessionLocal() as db:
        job = db.scalar(select(AiJob).where(AiJob.id == job_id))
        submission = db.scalar(select(YaumiyahSubmission).where(YaumiyahSubmission.id == submission_id))
        if job is None or submission is None:
            return

        image_url = submission.image_url
        job.status = "processing"
        job.started_at = datetime.now(timezone.utc)
        submission.status = "processing"
        db.commit()

    error_msg: str | None = None
    pipeline_out: dict | None = None
    try:
        pipeline_out = run_omr_pipeline(image_url)
    except Exception as exc:
        error_msg = _sanitize_error_message(exc)

    with SessionLocal() as db:
        job = db.scalar(select(AiJob).where(AiJob.id == job_id))
        submission = db.scalar(select(YaumiyahSubmission).where(YaumiyahSubmission.id == submission_id))
        if job is None or submission is None:
            return

        if error_msg is not None or pipeline_out is None:
            job.status = "failed"
            job.error_message = error_msg or "Pemrosesan OMR gagal"
            job.finished_at = datetime.now(timezone.utc)
            submission.status = "failed"
            db.commit()
            return

        try:
            db_items = {
                item.code: item
                for item in db.scalars(select(YaumiyahItem).order_by(YaumiyahItem.sort_order.asc())).all()
            }

            old_details = db.scalars(
                select(YaumiyahDetail).where(YaumiyahDetail.submission_id == submission.id)
            ).all()
            for d in old_details:
                db.delete(d)
            db.flush()

            for cell in pipeline_out["cells"]:
                db_item = db_items.get(cell["item_code"])
                if db_item is None:
                    continue
                db.add(
                    YaumiyahDetail(
                        submission_id=submission.id,
                        item_id=db_item.id,
                        day_of_week=cell["day_index"],
                        ai_status=cell["ai_status"],
                        ai_confidence=cell["ai_confidence"],
                        final_status=cell["final_status"],
                    )
                )

            result_payload = {
                "submission_id": str(submission.id),
                "student_id": str(submission.student_id),
                "week_id": str(submission.week_id),
                "layout_version": pipeline_out.get("layout_version", "v1"),
                "warped_image_url": pipeline_out["warped_image_url"],
                "qr_payload": pipeline_out["qr_payload"],
                "latency_ms": pipeline_out["latency_ms"],
                "mode": pipeline_out.get("mode", "cv_mobilenetv3_v1"),
                "cells": pipeline_out["cells"],
            }
            submission.warped_image_url = pipeline_out["warped_image_url"]
            submission.raw_ai_payload = result_payload
            submission.status = "needs_review"

            job.status = "needs_review"
            job.result = result_payload
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:
            db.rollback()
            job = db.scalar(select(AiJob).where(AiJob.id == job_id))
            submission = db.scalar(select(YaumiyahSubmission).where(YaumiyahSubmission.id == submission_id))
            if job is not None:
                job.status = "failed"
                job.error_message = _sanitize_error_message(exc)
                job.finished_at = datetime.now(timezone.utc)
            if submission is not None:
                submission.status = "failed"
            db.commit()


def _run_nlp_pipeline_task(job_id: uuid.UUID, session_id: uuid.UUID) -> None:
    """Phase 3 NLP background task: release DB connection before Gemini/ASR & LLM calls."""
    with SessionLocal() as db:
        job = db.scalar(select(AiJob).where(AiJob.id == job_id))
        session = db.scalar(select(MentoringSession).where(MentoringSession.id == session_id))
        if job is None or session is None:
            return

        payload_data = job.payload or {}
        audio_path = payload_data.get("audio_path")
        raw_text = session.raw_report_text

        job.status = "processing"
        job.started_at = datetime.now(timezone.utc)
        session.report_status = "processing"
        db.commit()

    error_msg: str | None = None
    nlp_result: dict | None = None
    try:
        nlp_result = run_nlp_report_pipeline(
            session_id=session_id,
            audio_path=audio_path,
            raw_text=raw_text,
        )
    except Exception as exc:
        error_msg = _sanitize_error_message(exc)

    with SessionLocal() as db:
        job = db.scalar(select(AiJob).where(AiJob.id == job_id))
        session = db.scalar(select(MentoringSession).where(MentoringSession.id == session_id))
        if job is None or session is None:
            return

        if error_msg is not None or nlp_result is None:
            job.status = "failed"
            job.error_message = error_msg or "Pemrosesan laporan gagal"
            job.finished_at = datetime.now(timezone.utc)
            session.report_status = "failed"
            db.commit()
            return

        try:
            session.transcript_text = nlp_result["transcript_text"]
            session.report_status = "needs_review"

            ambiguous_candidate_ids: set[str] = set()
            for card in nlp_result["students"]:
                if card.get("ambiguous_entity"):
                    ambiguous_candidate_ids.update(card.get("candidate_student_ids") or [])

            for card in nlp_result["students"]:
                sid_str = card.get("student_id")
                if not sid_str:
                    continue
                sid = uuid.UUID(str(sid_str))
                existing = db.scalar(
                    select(StudentWeeklyProgress).where(
                        StudentWeeklyProgress.student_id == sid,
                        StudentWeeklyProgress.week_id == session.week_id,
                    )
                )
                if existing is None:
                    existing = StudentWeeklyProgress(
                        session_id=session.id,
                        student_id=sid,
                        week_id=session.week_id,
                        attendance=card["attendance"],
                        comprehension_score=card["comprehension_score"],
                        attitude_notes=card["attitude_notes"],
                        sentiment=card["sentiment"],
                        ambiguous_entity=bool(card.get("ambiguous_entity")),
                        status="needs_review",
                    )
                    db.add(existing)
                else:
                    existing.session_id = session.id
                    existing.attendance = card["attendance"]
                    existing.comprehension_score = card["comprehension_score"]
                    existing.attitude_notes = card["attitude_notes"]
                    existing.sentiment = card["sentiment"]
                    existing.ambiguous_entity = bool(card.get("ambiguous_entity"))
                    existing.status = "needs_review"

            # Add audio_file_url into result for SplitScreenNlpVerifier convenience
            nlp_result["audio_file_url"] = session.audio_file_url
            job.status = "needs_review"
            job.result = nlp_result
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:
            db.rollback()
            job = db.scalar(select(AiJob).where(AiJob.id == job_id))
            session = db.scalar(select(MentoringSession).where(MentoringSession.id == session_id))
            if job is not None:
                job.status = "failed"
                job.error_message = _sanitize_error_message(exc)
                job.finished_at = datetime.now(timezone.utc)
            if session is not None:
                session.report_status = "failed"
            db.commit()


@router.get("/omr/layout")
def get_omr_layout(_: User = Depends(require_roles("admin_sekolah", "mentor", "master_admin"))) -> dict:
    return load_omr_layout()


@router.post("/jobs/omr", response_model=JobAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_omr_job(
    background_tasks: BackgroundTasks,
    student_id: uuid.UUID = Form(...),
    week_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> JobAcceptedResponse:
    student = db.scalar(
        select(Student).where(
            Student.id == student_id,
            Student.institution_id == inst_id,
            Student.is_active.is_(True),
        )
    )
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Peserta tidak ditemukan")

    week = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.id == week_id,
            AcademicWeek.institution_id == inst_id,
        )
    )
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    settings = get_settings()
    suffix = Path(file.filename or "scan.jpg").suffix or ".jpg"
    saved_name = f"omr_{student.id}_{week.week_number}_{uuid.uuid4().hex[:8]}{suffix}"
    saved_path = settings.storage_path / "omr" / saved_name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File gambar kosong")
    saved_path.write_bytes(content)

    submission = db.scalar(
        select(YaumiyahSubmission).where(
            YaumiyahSubmission.student_id == student.id,
            YaumiyahSubmission.week_id == week.id,
        )
    )
    if submission is None:
        submission = YaumiyahSubmission(
            student_id=student.id,
            week_id=week.id,
            uploaded_by=current_user.id,
            image_url=str(saved_path),
            status="queued",
        )
        db.add(submission)
        db.flush()
    else:
        submission.uploaded_by = current_user.id
        submission.image_url = str(saved_path)
        submission.status = "queued"

    job = AiJob(
        job_type="cv_omr",
        reference_id=submission.id,
        status="queued",
        payload={
            "student_id": str(student.id),
            "week_id": str(week.id),
            "image_path": str(saved_path),
        },
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(_run_omr_pipeline_task, job.id, submission.id)

    return JobAcceptedResponse(
        job_id=job.id,
        reference_id=submission.id,
        job_type="cv_omr",
        status="queued",
        message="Foto amalan yaumiyah masuk antrean pemrosesan OMR.",
    )


@router.post("/jobs/nlp", response_model=JobAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_nlp_job(
    background_tasks: BackgroundTasks,
    week_id: uuid.UUID = Form(...),
    group_id: Optional[uuid.UUID] = Form(default=None),
    raw_text: Optional[str] = Form(default=None),
    audio_file: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> JobAcceptedResponse:
    week = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.id == week_id,
            AcademicWeek.institution_id == inst_id,
        )
    )
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    if group_id is not None:
        group = db.scalar(
            select(MentoringGroup).where(
                MentoringGroup.id == group_id,
                MentoringGroup.institution_id == inst_id,
            )
        )
    elif current_user.role == "mentor":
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
            .order_by(MentoringGroup.grade_level.asc())
        )

    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kelompok mentoring tidak ditemukan")

    if not raw_text and audio_file is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Harap kirimkan teks laporan atau rekaman audio",
        )

    audio_path_str: Optional[str] = None
    audio_url_str: Optional[str] = None
    if audio_file is not None:
        settings = get_settings()
        suffix = Path(audio_file.filename or "report.webm").suffix or ".webm"
        saved_name = f"nlp_{group.id}_{week.week_number}_{uuid.uuid4().hex[:8]}{suffix}"
        saved_path = settings.storage_path / "nlp" / saved_name
        audio_bytes = await audio_file.read()
        if audio_bytes:
            saved_path.write_bytes(audio_bytes)
            audio_path_str = str(saved_path)
            audio_url_str = f"/storage/nlp/{saved_name}"

    session = db.scalar(
        select(MentoringSession).where(
            MentoringSession.group_id == group.id,
            MentoringSession.week_id == week.id,
        )
    )
    if session is None:
        session = MentoringSession(
            group_id=group.id,
            week_id=week.id,
            mentor_id=group.mentor_id or current_user.id,
            session_date=datetime.now(timezone.utc),
            mentor_present=True,
            raw_report_text=raw_text,
            audio_file_url=audio_url_str,
            report_status="queued",
        )
        db.add(session)
        db.flush()
    else:
        session.raw_report_text = raw_text
        if audio_url_str is not None:
            session.audio_file_url = audio_url_str
        session.report_status = "queued"

    job = AiJob(
        job_type="nlp_report",
        reference_id=session.id,
        status="queued",
        payload={
            "session_id": str(session.id),
            "group_id": str(group.id),
            "week_id": str(week.id),
            "audio_path": audio_path_str,
            "audio_file_url": audio_url_str,
            "has_audio": audio_path_str is not None,
            "has_text": bool(raw_text),
        },
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(_run_nlp_pipeline_task, job.id, session.id)

    return JobAcceptedResponse(
        job_id=job.id,
        reference_id=session.id,
        job_type="nlp_report",
        status="queued",
        message="Laporan mentoring masuk antrean ekstraksi NLP.",
    )


@router.get("/jobs/{job_id}", response_model=JobStatusOut)
def get_job_status(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: Optional[uuid.UUID] = Depends(resolve_optional_institution_id),
) -> JobStatusOut:
    job = db.scalar(select(AiJob).where(AiJob.id == job_id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job AI tidak ditemukan")
    if inst_id is not None:
        owner_inst: Optional[uuid.UUID] = None
        if job.job_type == "cv_omr":
            owner_inst = db.scalar(
                select(Student.institution_id)
                .join(YaumiyahSubmission, YaumiyahSubmission.student_id == Student.id)
                .where(YaumiyahSubmission.id == job.reference_id)
            )
        elif job.job_type == "nlp_report":
            owner_inst = db.scalar(
                select(MentoringGroup.institution_id)
                .join(MentoringSession, MentoringSession.group_id == MentoringGroup.id)
                .where(MentoringSession.id == job.reference_id)
            )
        elif job.job_type == "dl_predict":
            owner_inst = db.scalar(select(User.institution_id).where(User.id == job.reference_id))
        if owner_inst is not None and owner_inst != inst_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan data instansi Anda")
    return JobStatusOut.model_validate(job)


def _run_sync_dw_task() -> None:
    """Background task to refresh Kimball Star Schema after mentor verification."""
    with SessionLocal() as db:
        sync_dw(db)


def _run_dl_predict_task(job_id: uuid.UUID) -> None:
    """Background task to run Multi-Task GRU forecast on dw.fact_weekly_mentoring."""
    with SessionLocal() as db:
        job = db.scalar(select(AiJob).where(AiJob.id == job_id))
        if job is None:
            return
        job.status = "processing"
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        try:
            sync_dw(db)
            dl_out = run_dl_forecast_for_dw(db)
        except Exception as exc:
            job.status = "failed"
            job.error_message = _sanitize_error_message(exc)
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            return

        job.status = "verified"
        job.result = dl_out
        job.finished_at = datetime.now(timezone.utc)
        db.commit()


@router.post("/jobs/dl-predict", response_model=JobAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
def submit_dl_predict_job(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin_sekolah", "mentor", "master_admin")),
) -> JobAcceptedResponse:
    ref_id = current_user.id
    job = AiJob(
        job_type="dl_predict",
        reference_id=ref_id,
        status="queued",
        payload={"triggered_by": str(current_user.id)},
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(_run_dl_predict_task, job.id)

    return JobAcceptedResponse(
        job_id=job.id,
        reference_id=ref_id,
        job_type="dl_predict",
        status="queued",
        message="Prediksi Multi-Task GRU pekan depan masuk antrean pemrosesan.",
    )


@router.post("/yaumiyah/{submission_id}/verify")
@router.post("/jobs/omr/{submission_id}/verify")
def verify_omr_submission(
    submission_id: uuid.UUID,
    payload: OmrVerifyRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: Optional[uuid.UUID] = Depends(resolve_optional_institution_id),
) -> dict:
    submission = db.scalar(select(YaumiyahSubmission).where(YaumiyahSubmission.id == submission_id))
    if submission is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission tidak ditemukan")
    if inst_id is not None:
        st_inst = db.scalar(select(Student.institution_id).where(Student.id == submission.student_id))
        if st_inst != inst_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan data instansi Anda")

    items_by_code = {item.code: item for item in db.scalars(select(YaumiyahItem)).all()}
    verified_cells: list[dict] = []
    for cell in payload.cells:
        item = items_by_code.get(cell.item_code)
        if item is None:
            continue
        detail = db.scalar(
            select(YaumiyahDetail).where(
                YaumiyahDetail.submission_id == submission.id,
                YaumiyahDetail.item_id == item.id,
                YaumiyahDetail.day_of_week == cell.day_index,
            )
        )
        if detail is not None:
            detail.final_status = cell.final_status
        else:
            db.add(
                YaumiyahDetail(
                    submission_id=submission.id,
                    item_id=item.id,
                    day_of_week=cell.day_index,
                    ai_status=cell.final_status,
                    ai_confidence=1.0,
                    final_status=cell.final_status,
                )
            )
        verified_cells.append(cell.model_dump())

    submission.status = "verified"
    submission.verified_at = datetime.now(timezone.utc)

    raw_payload = submission.raw_ai_payload or {}
    latency_ms = raw_payload.get("latency_ms") if isinstance(raw_payload, dict) else None

    # Mandatory evaluation log per AGENTS.md
    log_entry = AiEvaluationLog(
        module="cv_omr",
        reference_id=submission.id,
        raw_ai_output=raw_payload,
        human_verified_output={"cells": verified_cells},
        latency_ms=latency_ms,
    )
    db.add(log_entry)
    db.commit()
    background_tasks.add_task(_run_sync_dw_task)

    return {"submission_id": str(submission.id), "status": "verified", "logged_evaluation_id": str(log_entry.id)}


@router.post("/sessions/{session_id}/verify-progress")
@router.post("/jobs/nlp/{session_id}/verify")
def verify_nlp_session(
    session_id: uuid.UUID,
    payload: NlpVerifyRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("mentor", "admin_sekolah", "master_admin")),
    inst_id: Optional[uuid.UUID] = Depends(resolve_optional_institution_id),
) -> dict:
    session = db.scalar(select(MentoringSession).where(MentoringSession.id == session_id))
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sesi mentoring tidak ditemukan")
    if inst_id is not None:
        grp_inst = db.scalar(select(MentoringGroup.institution_id).where(MentoringGroup.id == session.group_id))
        if grp_inst != inst_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan data instansi Anda")

    latest_job = db.scalar(
        select(AiJob)
        .where(AiJob.job_type == "nlp_report", AiJob.reference_id == session.id)
        .order_by(AiJob.created_at.desc())
    )
    raw_job_result = latest_job.result if (latest_job and isinstance(latest_job.result, dict)) else {}
    latency_ms = raw_job_result.get("latency_ms")

    seen_student_ids: set[uuid.UUID] = set()
    for item in payload.students:
        if item.student_id in seen_student_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Terdapat data siswa ganda pada formulir konfirmasi.",
            )
        seen_student_ids.add(item.student_id)

    if seen_student_ids:
        sess_inst_id = db.scalar(
            select(MentoringGroup.institution_id).where(MentoringGroup.id == session.group_id)
        )
        matched_students = db.scalars(
            select(Student).where(Student.id.in_(list(seen_student_ids)))
        ).all()
        if len(matched_students) != len(seen_student_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ada peserta yang tidak ditemukan pada sistem.",
            )
        for st in matched_students:
            if sess_inst_id is not None and st.institution_id != sess_inst_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bukan data instansi Anda",
                )

    raw_snapshot: list[dict] = []
    verified_snapshot: list[dict] = []
    now = datetime.now(timezone.utc)

    for item in payload.students:
        progress = db.scalar(
            select(StudentWeeklyProgress).where(
                StudentWeeklyProgress.student_id == item.student_id,
                StudentWeeklyProgress.week_id == session.week_id,
            )
        )
        comp_score = None if item.attendance in {"izin", "sakit", "alpa"} else item.comprehension_score
        if progress is not None:
            raw_snapshot.append(
                {
                    "student_id": str(item.student_id),
                    "attendance": progress.attendance,
                    "comprehension_score": progress.comprehension_score,
                    "attitude_notes": progress.attitude_notes,
                    "sentiment": progress.sentiment,
                }
            )
            progress.attendance = item.attendance
            progress.comprehension_score = comp_score
            progress.attitude_notes = item.attitude_notes
            progress.sentiment = item.sentiment
            progress.ambiguous_entity = False
            progress.status = "verified"
            progress.verified_at = now
        else:
            progress = StudentWeeklyProgress(
                session_id=session.id,
                student_id=item.student_id,
                week_id=session.week_id,
                attendance=item.attendance,
                comprehension_score=comp_score,
                attitude_notes=item.attitude_notes,
                sentiment=item.sentiment,
                ambiguous_entity=False,
                status="verified",
                verified_at=now,
            )
            db.add(progress)
        verified_snapshot.append(
            {
                "student_id": str(item.student_id),
                "attendance": item.attendance,
                "comprehension_score": comp_score,
                "attitude_notes": item.attitude_notes,
                "sentiment": item.sentiment,
            }
        )

    if payload.transcript_text is not None:
        session.transcript_text = payload.transcript_text
    session.report_status = "verified"

    raw_ai_output = (
        raw_job_result
        if raw_job_result
        else {"students": raw_snapshot, "transcript": session.transcript_text}
    )
    log_entry = AiEvaluationLog(
        module="nlp_ie",
        reference_id=session.id,
        raw_ai_output=raw_ai_output,
        human_verified_output={
            "transcript": session.transcript_text,
            "students": verified_snapshot,
        },
        latency_ms=latency_ms,
    )
    db.add(log_entry)
    db.commit()
    background_tasks.add_task(_run_sync_dw_task)

    return {"session_id": str(session.id), "status": "verified", "logged_evaluation_id": str(log_entry.id)}
