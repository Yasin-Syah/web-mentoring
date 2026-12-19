import os

# Wajib diset sebelum import faster_whisper / huggingface_hub agar unduhan tidak macet di hf_xet
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

import base64
from functools import lru_cache
from pathlib import Path
import time
from typing import Any, Sequence
import wave

import numpy as np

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

    try:
        return WhisperModel(model_size, device="cpu", compute_type=compute_type, local_files_only=True)
    except Exception:
        return WhisperModel(model_size, device="cpu", compute_type=compute_type)


def _load_pcm16_mono_float32(wav_path: str | Path) -> np.ndarray:
    """Read 16kHz mono PCM16 WAV as float32 [-1, 1] numpy array (bypasses PyAV metadata_errors mismatch)."""
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    if not raw:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


_AUDIO_MIME_BY_SUFFIX: dict[str, str] = {
    ".wav": "audio/wav",
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
}


_RETRYABLE_STATUS_CODES: set[int] = {429, 500, 502, 503, 504}


def _post_gemini_with_fallback(
    candidates: list[str],
    api_key: str,
    body: dict[str, Any],
    timeout: float = 60.0,
) -> tuple[dict[str, Any], str]:
    """Call Gemini generateContent using header auth with retry and model fallback.

    Sends the API key exclusively via the x-goog-api-key header (never in the URL)
    so exception strings and logs cannot accidentally leak credentials.
    """
    import httpx

    deduped: list[str] = []
    for item in candidates:
        name = (item or "").strip()
        if name and name not in deduped:
            deduped.append(name)
    if not deduped:
        raise RuntimeError("Tidak ada model Gemini yang dikonfigurasi.")

    headers = {
        "x-goog-api-key": api_key.strip(),
        "Content-Type": "application/json",
    }

    last_status: int | None = None
    last_network_error = False

    for candidate in deduped:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{candidate}:generateContent"
        )
        for attempt in range(2):
            try:
                resp = httpx.post(url, headers=headers, json=body, timeout=timeout)
            except (httpx.TimeoutException, httpx.TransportError):
                last_network_error = True
                if attempt == 0:
                    time.sleep(1.5)
                    continue
                break

            if resp.status_code == 200:
                return resp.json(), candidate

            last_status = resp.status_code
            if resp.status_code == 404:
                break
            if resp.status_code in _RETRYABLE_STATUS_CODES:
                if attempt == 0:
                    time.sleep(1.5)
                    continue
                break
            # Non-retryable error (e.g. 400, 401, 403): stop immediately
            if resp.status_code in {401, 403}:
                raise RuntimeError(
                    "Konfigurasi kunci layanan AI tidak valid atau dibatasi. Hubungi admin sistem."
                )
            raise RuntimeError(
                f"Layanan AI suara gagal merespons (HTTP {resp.status_code}). Silakan coba lagi."
            )

    if last_status in {502, 503, 504} or last_network_error:
        raise RuntimeError(
            "Layanan AI suara Google sedang sibuk sementara (503). "
            "Silakan coba kirim ulang beberapa detik lagi, atau gunakan tab Teks."
        )
    if last_status == 429:
        raise RuntimeError(
            "Batas sementara layanan AI suara tercapai (429). "
            "Silakan tunggu sekitar 1 menit lalu kirim ulang, atau gunakan tab Teks."
        )
    if last_status in {401, 403}:
        raise RuntimeError(
            "Konfigurasi kunci layanan AI tidak valid atau dibatasi. Hubungi admin sistem."
        )
    if last_status is not None:
        raise RuntimeError(
            f"Layanan AI suara gagal merespons (HTTP {last_status}). Silakan coba lagi."
        )
    raise RuntimeError("Layanan AI suara gagal merespons. Silakan coba lagi.")


def _transcribe_with_gemini(
    audio_path: str | Path,
    initial_prompt: str,
    api_key: str,
    model_name: str,
) -> dict[str, Any]:
    """Transcribe mentoring voice note via Gemini multimodal generateContent (no local Whisper/ffmpeg needed)."""
    src = Path(audio_path)
    raw_bytes = src.read_bytes()
    mime_type = _AUDIO_MIME_BY_SUFFIX.get(src.suffix.lower(), "audio/webm")

    duration_sec = 0.0
    if src.suffix.lower() == ".wav":
        try:
            with wave.open(str(src), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate() or 16000
                duration_sec = round(frames / float(rate), 2)
        except Exception:
            pass

    prompt_text = (
        "Transkripsikan rekaman suara laporan mentor Bahasa Indonesia ini secara verbatim dan rapi "
        "tanpa menambahkan komentar atau format markdown. "
        f"Konteks nama siswa & istilah Islami: {initial_prompt}"
    )
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": prompt_text},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64.b64encode(raw_bytes).decode("ascii"),
                        }
                    },
                ],
            }
        ],
        "generationConfig": {"temperature": 0.0},
    }

    candidates = [model_name]
    if model_name != "gemini-2.5-flash-lite":
        candidates.append("gemini-2.5-flash-lite")

    data, used_model = _post_gemini_with_fallback(
        candidates=candidates,
        api_key=api_key,
        body=body,
        timeout=60.0,
    )

    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    transcript = " ".join(str(p.get("text", "")).strip() for p in parts if p.get("text")).strip()
    return {
        "transcript": transcript,
        "language": "id",
        "duration_sec": duration_sec,
        "model_size": f"gemini:{used_model}",
        "compute_type": "cloud_api",
    }


def _transcribe_with_groq(
    wav_path: str | Path,
    initial_prompt: str,
    api_key: str,
    model_name: str,
) -> dict[str, Any]:
    """Transcribe audio via Groq Cloud Whisper API (free tier, low-RAM cloud deployment)."""
    import httpx

    wav_file = Path(wav_path)
    duration_sec = 0.0
    try:
        with wave.open(str(wav_file), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or 16000
            duration_sec = round(frames / float(rate), 2)
    except Exception:
        pass

    with wav_file.open("rb") as fh:
        resp = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            data={
                "model": model_name,
                "language": "id",
                "prompt": initial_prompt[:800],
                "response_format": "json",
                "temperature": "0",
            },
            files={"file": (wav_file.name, fh, "audio/wav")},
            timeout=60.0,
        )
    resp.raise_for_status()
    payload = resp.json()
    transcript = str(payload.get("text", "")).strip()
    return {
        "transcript": transcript,
        "language": "id",
        "duration_sec": duration_sec,
        "model_size": f"groq:{model_name}",
        "compute_type": "cloud_api",
    }


def transcribe_audio(
    wav_path: str | Path,
    initial_prompt: str,
    model_size: str | None = None,
    compute_type: str | None = None,
) -> dict[str, Any]:
    """Transcribe audio via Gemini (when GEMINI_API_KEY set), Groq Whisper, or local faster-whisper."""
    settings = get_settings()
    if settings.GEMINI_API_KEY.strip():
        try:
            return _transcribe_with_gemini(
                audio_path=wav_path,
                initial_prompt=initial_prompt,
                api_key=settings.GEMINI_API_KEY.strip(),
                model_name=settings.GEMINI_ASR_MODEL,
            )
        except Exception:
            if settings.GROQ_API_KEY.strip():
                return _transcribe_with_groq(
                    wav_path=wav_path,
                    initial_prompt=initial_prompt,
                    api_key=settings.GROQ_API_KEY.strip(),
                    model_name=settings.GROQ_WHISPER_MODEL,
                )
            raise

    if settings.GROQ_API_KEY.strip():
        return _transcribe_with_groq(
            wav_path=wav_path,
            initial_prompt=initial_prompt,
            api_key=settings.GROQ_API_KEY.strip(),
            model_name=settings.GROQ_WHISPER_MODEL,
        )

    size = model_size or settings.WHISPER_MODEL_SIZE
    ctype = compute_type or settings.WHISPER_COMPUTE_TYPE

    model = _load_whisper_model(size, ctype)
    audio_f32 = _load_pcm16_mono_float32(wav_path)
    segments, info = model.transcribe(
        audio_f32,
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
