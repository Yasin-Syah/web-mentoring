from pathlib import Path
import time
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.orm import MentoringGroup, MentoringSession, Student, WeeklyMaterial
from app.pipelines.nlp_report.audio_prep import prepare_audio_for_asr
from app.pipelines.nlp_report.extractor import extract_session_progress
from app.pipelines.nlp_report.postprocess import postprocess_extraction
from app.pipelines.nlp_report.schemas import RosterStudentContext
from app.pipelines.nlp_report.transcriber import build_dynamic_initial_prompt, transcribe_audio


def run_nlp_report_pipeline(
    session_id: uuid.UUID | str,
    audio_path: str | None = None,
    raw_text: str | None = None,
    db: Session | None = None,
) -> dict[str, Any]:
    """Run end-to-end NLP report pipeline: (Audio -> VAD -> Whisper) + LLM JSON Extraction + Postprocess."""
    t_start = time.perf_counter()
    sid = uuid.UUID(str(session_id))

    owns_session = db is None
    session_db = db or SessionLocal()
    try:
        mentoring_session = session_db.scalar(select(MentoringSession).where(MentoringSession.id == sid))
        if mentoring_session is None:
            raise ValueError(f"Sesi mentoring {sid} tidak ditemukan")

        group = session_db.scalar(
            select(MentoringGroup).where(MentoringGroup.id == mentoring_session.group_id)
        )
        students = session_db.scalars(
            select(Student)
            .where(Student.group_id == mentoring_session.group_id, Student.is_active.is_(True))
            .order_by(Student.nis.asc())
        ).all()
        material = (
            session_db.scalar(
                select(WeeklyMaterial)
                .where(
                    WeeklyMaterial.week_id == mentoring_session.week_id,
                    WeeklyMaterial.grade_level == group.grade_level,
                )
                .order_by(WeeklyMaterial.created_at.desc())
            )
            if group is not None
            else None
        )

        roster = [
            RosterStudentContext(
                student_id=str(s.id),
                full_name=s.full_name,
                aliases=list(s.aliases or []),
            )
            for s in students
        ]
        roster_by_id = {str(s.id): s for s in students}
        material_title = material.title if material else "Mentoring Islami Pekanan"
        material_objectives = material.key_objectives if material else "Pembinaan adab, tilawah, dan shalat wajib."
    finally:
        if owns_session:
            session_db.close()

    vad_metadata: dict[str, Any] | None = None
    asr_metadata: dict[str, Any] | None = None
    transcript = (raw_text or "").strip()

    if audio_path and not transcript:
        settings = get_settings()
        initial_prompt = build_dynamic_initial_prompt(roster, material_title=material_title)
        if settings.GEMINI_API_KEY.strip():
            # Cloud Gemini mode accepts native audio (webm/wav/ogg/mp3) directly without ffmpeg
            asr_input: str | Path = audio_path
            vad_metadata = {"mode": "gemini_direct_audio", "kept_speech_sec": None}
        else:
            asr_input, vad_metadata = prepare_audio_for_asr(
                audio_path,
                output_dir=settings.storage_path / "nlp" / "tmp",
            )
        asr_out = transcribe_audio(asr_input, initial_prompt=initial_prompt)
        transcript = asr_out["transcript"]
        asr_metadata = {
            "model_size": asr_out["model_size"],
            "compute_type": asr_out["compute_type"],
            "duration_sec": asr_out["duration_sec"],
            "initial_prompt": initial_prompt,
        }
    elif audio_path and transcript:
        # Both audio and text supplied; preserve text as primary transcript
        asr_metadata = {"mode": "text_override_with_audio"}

    if not transcript:
        raise ValueError("Transkrip atau teks laporan kosong dan tidak dapat diekstrak.")

    raw_extraction, provider_used = extract_session_progress(
        transcript=transcript,
        roster=roster,
        material_title=material_title,
        material_objectives=material_objectives,
    )
    final_extraction = postprocess_extraction(raw_extraction, roster=roster, transcript=transcript)

    students_payload: list[dict[str, Any]] = []
    for item in final_extraction.students:
        matched_student = roster_by_id.get(item.student_id) if item.student_id else None
        students_payload.append(
            {
                "student_id": item.student_id,
                "student_name": matched_student.full_name if matched_student else item.mentioned_name,
                "nis": matched_student.nis if matched_student else "-",
                "mentioned_name": item.mentioned_name,
                "mentioned_in_report": item.mentioned_in_report,
                "attendance": item.attendance.value,
                "comprehension_score": item.comprehension_score,
                "attitude_notes": item.attitude_notes,
                "sentiment": item.sentiment.value,
                "ambiguous_entity": item.ambiguous_entity,
                "candidate_student_ids": item.candidate_student_ids,
                "evidence_quote": item.evidence_quote,
                "status": "needs_review",
            }
        )

    latency_ms = int(round((time.perf_counter() - t_start) * 1000))
    return {
        "session_id": str(sid),
        "transcript_text": transcript,
        "session_summary": final_extraction.session_summary,
        "provider": provider_used,
        "vad": vad_metadata,
        "asr": asr_metadata,
        "latency_ms": latency_ms,
        "students": students_payload,
    }
