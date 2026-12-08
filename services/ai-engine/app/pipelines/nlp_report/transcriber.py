from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

from app.core.config import get_settings
from app.pipelines.nlp_report.schemas import RosterStudentContext

ISLAMIC_MENTORING_GLOSSARY: list[str] = [
    "tilawah",
    "murajaah",
    "shalat dhuha",
    "shalat subuh",
    "hafalan",
    "adab",
    "saung",
    "mentoring",
    "yaumiyah",
    "birrul walidain",
]


def build_dynamic_initial_prompt(
    roster: Sequence[RosterStudentContext],
    material_title: str | None = None,
    glossary: Sequence[str] = ISLAMIC_MENTORING_GLOSSARY,
) -> str:
    """Build dynamic faster-whisper initial_prompt from student names, aliases, material, and Islamic terms."""
    student_tokens: list[str] = []
    for student in roster:
        student_tokens.append(student.full_name)
        for alias in student.aliases:
            if alias and alias not in student_tokens:
                student_tokens.append(alias)

    roster_part = ", ".join(student_tokens) if student_tokens else "-"
    glossary_part = ", ".join(glossary)
    material_part = material_title.strip() if material_title else "Mentoring Islami Pekanan"

    return (
        f"Laporan mentoring Islami Sekolah Alam Purwakarta. "
        f"Materi pekan ini: {material_part}. "
        f"Nama dan panggilan siswa: {roster_part}. "
        f"Istilah mentoring: {glossary_part}."
    )


@lru_cache(maxsize=2)
def _load_whisper_model(model_size: str, compute_type: str):
    from faster_whisper import WhisperModel

    return WhisperModel(model_size, device="cpu", compute_type=compute_type)


def transcribe_audio(
    wav_path: str | Path,
    initial_prompt: str,
    model_size: str | None = None,
    compute_type: str | None = None,
) -> dict[str, Any]:
    """Transcribe 16kHz mono WAV using faster-whisper (small, int8, id, condition_on_previous_text=False)."""
    settings = get_settings()
    size = model_size or settings.WHISPER_MODEL_SIZE
    ctype = compute_type or settings.WHISPER_COMPUTE_TYPE

    model = _load_whisper_model(size, ctype)
    segments, info = model.transcribe(
        str(wav_path),
        language="id",
        initial_prompt=initial_prompt,
        condition_on_previous_text=False,
        beam_size=5,
    )
    segment_texts: list[str] = []
    for seg in segments:
        txt = seg.text.strip()
        if txt:
            segment_texts.append(txt)

    transcript = " ".join(segment_texts).strip()
    return {
        "transcript": transcript,
        "language": getattr(info, "language", "id"),
        "duration_sec": round(float(getattr(info, "duration", 0.0)), 2),
        "model_size": size,
        "compute_type": ctype,
    }
