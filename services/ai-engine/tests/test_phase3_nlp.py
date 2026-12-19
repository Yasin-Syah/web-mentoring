import os
from pathlib import Path
import sys
import uuid
import wave

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_PATH = SERVICE_ROOT / "test_phase3.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.seed_data import GROUP_SD5_ID, WEEK_IDS  # noqa: E402
from app.main import app  # noqa: E402
from app.models.orm import AiEvaluationLog, StudentWeeklyProgress  # noqa: E402
from app.pipelines.nlp_report.audio_prep import prepare_audio_for_asr  # noqa: E402
from app.pipelines.nlp_report.eval_nlp import build_benchmark_scenarios  # noqa: E402
from app.pipelines.nlp_report.extractor import extract_session_progress  # noqa: E402
from app.pipelines.nlp_report.postprocess import postprocess_extraction  # noqa: E402
from app.pipelines.nlp_report.transcriber import build_dynamic_initial_prompt  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


def test_five_indonesian_mentoring_scenarios_extractor_and_postprocess() -> None:
    roster, scenarios = build_benchmark_scenarios()

    for scen in scenarios:
        raw_res, provider = extract_session_progress(
            transcript=scen["text"],
            roster=roster,
            material_title="Adab Menjaga Shalat & Tilawah",
            material_objectives="Membiasakan shalat awal waktu dan menjaga hafalan.",
            provider="local_heuristic",
        )
        assert provider == "local_heuristic"
        final_res = postprocess_extraction(raw_res, roster=roster, transcript=scen["text"])

        if scen.get("expect_ambiguous"):
            amb_items = [s for s in final_res.students if s.ambiguous_entity]
            assert len(amb_items) == 1
            assert amb_items[0].student_id is None
            assert set(amb_items[0].candidate_student_ids) == {"s-4", "s-5"}
            assert amb_items[0].evidence_quote

        if "expect_unmentioned_count" in scen:
            unmentioned = [s for s in final_res.students if not s.mentioned_in_report]
            assert len(unmentioned) == scen["expect_unmentioned_count"]
            for u in unmentioned:
                assert u.comprehension_score is None

        by_sid = {s.student_id: s for s in final_res.students if s.student_id}
        for gt in scen["gt"]:
            pred = by_sid[gt["student_id"]]
            assert pred.attendance.value == gt["attendance"]
            assert pred.sentiment.value == gt["sentiment"]
            if gt["attendance"] in {"izin", "sakit", "alpa"}:
                assert pred.comprehension_score is None
            else:
                assert pred.comprehension_score is not None
                assert abs(pred.comprehension_score - gt["comprehension_score"]) <= 1
            assert pred.evidence_quote


def test_dynamic_initial_prompt_contains_roster_and_glossary() -> None:
    roster, _ = build_benchmark_scenarios()
    prompt = build_dynamic_initial_prompt(roster, material_title="Birrul Walidain & Adab")
    assert "Muhammad Farhan Pratama" in prompt
    assert "Aan" in prompt
    assert "Birrul Walidain & Adab" in prompt
    assert "tilawah" in prompt
    assert "murajaah" in prompt
    assert "saung" in prompt


def test_audio_prep_ffmpeg_16k_mono_and_vad(tmp_path: Path) -> None:
    # Synthesize 2 seconds 44.1kHz stereo WAV: 0.8s silence + 0.6s 440Hz tone + 0.6s silence
    src_wav = tmp_path / "sample_stereo_44k.wav"
    sr = 44100
    t_tone = np.linspace(0, 0.6, int(sr * 0.6), endpoint=False)
    tone = (0.5 * 32767 * np.sin(2 * np.pi * 440.0 * t_tone)).astype(np.int16)
    sil_a = np.zeros(int(sr * 0.8), dtype=np.int16)
    sil_b = np.zeros(int(sr * 0.6), dtype=np.int16)
    mono = np.concatenate([sil_a, tone, sil_b])
    stereo = np.stack([mono, mono], axis=1)

    with wave.open(str(src_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())

    clean_wav, vad_meta = prepare_audio_for_asr(src_wav, output_dir=tmp_path / "vad_out")
    assert clean_wav.exists()
    with wave.open(str(clean_wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 16000
        assert wf.getsampwidth() == 2
    assert vad_meta["kept_sec"] <= vad_meta["original_sec"]


def test_api_async_nlp_job_and_verify_progress(client: TestClient) -> None:
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "salman@sekolahalampurwakarta.sch.id", "password": "password123"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    week_id = str(WEEK_IDS[0])

    spoken_report = (
        "Alhamdulillah sesi di Saung Pinus berjalan lancar. "
        "Aan sangat paham materi adab shalat dan aktif menjawab. "
        "Zayd juga tertib tilawahnya. "
        "Sedangkan Rayyan izin karena acara keluarga. "
        "Bintang hari ini kurang fokus dan ngobrol sehingga butuh perhatian."
    )

    resp = client.post(
        "/api/v1/jobs/nlp",
        headers={"Authorization": f"Bearer {token}"},
        data={
            "week_id": week_id,
            "group_id": str(GROUP_SD5_ID),
            "raw_text": spoken_report,
        },
    )
    assert resp.status_code == 202, resp.text
    accepted = resp.json()
    job_id = accepted["job_id"]
    session_id = accepted["reference_id"]

    job_resp = client.get(f"/api/v1/jobs/{job_id}", headers={"Authorization": f"Bearer {token}"})
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "needs_review", job_data
    students = job_data["result"]["students"]
    assert len(students) == 5

    by_name = {s["student_name"]: s for s in students}
    assert by_name["Muhammad Farhan Pratama"]["sentiment"] == "positif"
    assert by_name["Rayyan Al-Fatih"]["attendance"] == "izin"
    assert by_name["Rayyan Al-Fatih"]["comprehension_score"] is None
    assert by_name["Bintang Ramadhan"]["sentiment"] == "butuh_perhatian"
    assert by_name["Daffa Hakim Nugroho"]["mentioned_in_report"] is False

    verify_payload = {
        "transcript_text": spoken_report,
        "students": [
            {
                "student_id": s["student_id"],
                "attendance": s["attendance"],
                "comprehension_score": s["comprehension_score"] if s["attendance"] == "hadir" else None,
                "attitude_notes": s["attitude_notes"],
                "sentiment": s["sentiment"],
            }
            for s in students
            if s["student_id"]
        ],
    }
    verify_resp = client.post(
        f"/api/v1/sessions/{session_id}/verify-progress",
        headers={"Authorization": f"Bearer {token}"},
        json=verify_payload,
    )
    assert verify_resp.status_code == 200, verify_resp.text
    assert verify_resp.json()["status"] == "verified"

    with SessionLocal() as db:
        eval_log = db.scalar(
            select(AiEvaluationLog).where(
                AiEvaluationLog.module == "nlp_ie",
                AiEvaluationLog.reference_id == uuid.UUID(session_id),
            )
        )
        assert eval_log is not None
        assert eval_log.raw_ai_output
        assert eval_log.human_verified_output

        verified_rows = db.scalars(
            select(StudentWeeklyProgress).where(
                StudentWeeklyProgress.session_id == uuid.UUID(session_id),
                StudentWeeklyProgress.status == "verified",
            )
        ).all()
        assert len(verified_rows) == 5


def test_collective_statement_with_kecuali_exceptions() -> None:
    from app.pipelines.nlp_report.schemas import RosterStudentContext

    roster = [
        RosterStudentContext(student_id="s-1", full_name="Muhammad Farhan Pratama", aliases=["Farhan", "Aan"]),
        RosterStudentContext(student_id="s-2", full_name="Zayd Abdurrahman", aliases=["Zayd", "Zaid"]),
        RosterStudentContext(student_id="s-3", full_name="Rayyan Al-Fatih", aliases=["Rayyan", "Yan"]),
        RosterStudentContext(student_id="s-4", full_name="Bintang Ramadhan", aliases=["Bintang", "Bin"]),
        RosterStudentContext(student_id="s-5", full_name="Daffa Hakim Nugroho", aliases=["Daffa", "Daf"]),
    ]
    transcript = (
        "Mentoring hari ini semuanya hadir, hadir kecuali Muhammad Farhan Pratama. "
        "Halapun untuk pemahamannya, semuanya sangat baik kecuali Zayd Abdurrahman "
        "untuk kelasnya berjalan secara positif keseluruhannya."
    )

    raw_res, _ = extract_session_progress(
        transcript=transcript,
        roster=roster,
        material_title="Adab Menjaga Shalat Lima Waktu",
        material_objectives="Membiasakan shalat di awal waktu.",
        provider="local_heuristic",
    )
    final_res = postprocess_extraction(raw_res, roster=roster, transcript=transcript)
    by_sid = {s.student_id: s for s in final_res.students}

    assert by_sid["s-1"].attendance.value == "alpa"
    assert by_sid["s-1"].comprehension_score is None
    assert by_sid["s-1"].sentiment.value == "butuh_perhatian"

    assert by_sid["s-2"].attendance.value == "hadir"
    assert by_sid["s-2"].comprehension_score == 2
    assert by_sid["s-2"].sentiment.value == "butuh_perhatian"

    for sid in ("s-3", "s-4", "s-5"):
        assert by_sid[sid].attendance.value == "hadir"
        assert by_sid[sid].comprehension_score >= 4
        assert by_sid[sid].sentiment.value == "positif"
        assert by_sid[sid].mentioned_in_report is True


def test_collective_terkecuali_and_seluruh_siswa_variants() -> None:
    from app.pipelines.nlp_report.schemas import RosterStudentContext

    roster = [
        RosterStudentContext(student_id="s-1", full_name="Muhammad Farhan Pratama", aliases=["Farhan", "Aan"]),
        RosterStudentContext(student_id="s-2", full_name="Zayd Abdurrahman", aliases=["Zayd", "Zaid"]),
        RosterStudentContext(student_id="s-3", full_name="Rayyan Al-Fatih", aliases=["Rayyan", "Yan"]),
        RosterStudentContext(student_id="s-4", full_name="Bintang Ramadhan", aliases=["Bintang", "Bin"]),
        RosterStudentContext(student_id="s-5", full_name="Daffa Hakim Nugroho", aliases=["Daffa", "Daf"]),
    ]
    transcript = (
        "Hari ini seluruh siswa hadir, terkecuali Muhammad Farhan Pratama. "
        "Sejauh ini pemahaman siap siswa sangat-sangat baik, kecuali Bintang Ramadhan. "
        "Hari ini kula kelas berjalan dengan sangat positif."
    )

    raw_res, _ = extract_session_progress(
        transcript=transcript,
        roster=roster,
        material_title="Adab Berteman",
        material_objectives="Menghormati guru dan teman.",
        provider="local_heuristic",
    )
    final_res = postprocess_extraction(raw_res, roster=roster, transcript=transcript)
    by_sid = {s.student_id: s for s in final_res.students}

    assert by_sid["s-1"].attendance.value == "alpa"
    assert by_sid["s-1"].comprehension_score is None
    assert by_sid["s-1"].sentiment.value == "butuh_perhatian"

    assert by_sid["s-4"].attendance.value == "hadir"
    assert by_sid["s-4"].comprehension_score == 2
    assert by_sid["s-4"].sentiment.value == "butuh_perhatian"

    for sid in ("s-2", "s-3", "s-5"):
        assert by_sid[sid].attendance.value == "hadir"
        assert by_sid[sid].comprehension_score == 5
        assert by_sid[sid].sentiment.value == "positif"
        assert by_sid[sid].mentioned_in_report is True


def test_collective_comprehension_with_attitude_exception() -> None:
    from app.pipelines.nlp_report.schemas import RosterStudentContext

    roster = [
        RosterStudentContext(student_id="s-1", full_name="Muhammad Farhan Pratama", aliases=["Farhan", "Aan"]),
        RosterStudentContext(student_id="s-2", full_name="Zayd Abdurrahman", aliases=["Zayd", "Zaid"]),
        RosterStudentContext(student_id="s-3", full_name="Rayyan Al-Fatih", aliases=["Rayyan", "Yan"]),
        RosterStudentContext(student_id="s-4", full_name="Bintang Ramadhan", aliases=["Bintang", "Bin"]),
        RosterStudentContext(student_id="s-5", full_name="Daffa Hakim Nugroho", aliases=["Daffa", "Daf"]),
    ]
    transcript = (
        "Hari ini mentoring berjalan dengan baik. "
        "Semua siswa paham dengan apa yang disampaikan. "
        "Akan tetapi sikap dari Zayd Abdurrahman kurang baik."
    )

    raw_res, _ = extract_session_progress(
        transcript=transcript,
        roster=roster,
        material_title="Adab Menjaga Shalat",
        material_objectives="Membiasakan shalat dan adab.",
        provider="local_heuristic",
    )
    final_res = postprocess_extraction(raw_res, roster=roster, transcript=transcript)
    by_sid = {s.student_id: s for s in final_res.students}

    assert by_sid["s-2"].attendance.value == "hadir"
    assert by_sid["s-2"].sentiment.value == "butuh_perhatian"
    assert by_sid["s-2"].mentioned_in_report is True

    for sid in ("s-1", "s-3", "s-4", "s-5"):
        assert by_sid[sid].attendance.value == "hadir"
        assert (by_sid[sid].comprehension_score or 0) >= 4
        assert by_sid[sid].sentiment.value == "positif"
        assert by_sid[sid].mentioned_in_report is True


def test_gemini_transcribe_503_retries_falls_back_and_uses_header_auth(monkeypatch, tmp_path: Path) -> None:
    import httpx
    from app.pipelines.nlp_report import transcriber

    audio_file = tmp_path / "voice.webm"
    audio_file.write_bytes(b"fake-audio-bytes")
    dummy_key = "AIzaDummySecretKey1234567890"
    calls: list[tuple[str, dict]] = []

    monkeypatch.setattr(transcriber.time, "sleep", lambda _: None)

    def fake_post(url: str, headers=None, json=None, timeout=None):
        calls.append((url, headers or {}))
        if "gemini-2.5-flash:" in url:
            return httpx.Response(503, json={"error": {"message": "overloaded"}})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "Semua siswa hadir dan bersemangat."}]}}
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    result = transcriber._transcribe_with_gemini(
        audio_path=audio_file,
        initial_prompt="Konteks mentoring",
        api_key=dummy_key,
        model_name="gemini-2.5-flash",
    )

    assert result["transcript"] == "Semua siswa hadir dan bersemangat."
    assert result["model_size"] == "gemini:gemini-2.5-flash-lite"
    assert len(calls) == 3  # 2 retries on gemini-2.5-flash + 1 success on lite
    for url, headers in calls:
        assert "key=" not in url
        assert headers.get("x-goog-api-key") == dummy_key


def test_gemini_transcribe_all_503_hides_api_key(monkeypatch, tmp_path: Path) -> None:
    import httpx
    from app.pipelines.nlp_report import transcriber

    audio_file = tmp_path / "voice.webm"
    audio_file.write_bytes(b"fake-audio-bytes")
    dummy_key = "AIzaDummySecretKey1234567890"

    monkeypatch.setattr(transcriber.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, headers=None, json=None, timeout=None: httpx.Response(503),
    )

    with pytest.raises(RuntimeError) as exc_info:
        transcriber._transcribe_with_gemini(
            audio_path=audio_file,
            initial_prompt="Konteks mentoring",
            api_key=dummy_key,
            model_name="gemini-2.5-flash",
        )

    msg = str(exc_info.value)
    assert dummy_key not in msg
    assert "generativelanguage.googleapis.com" not in msg
    assert "503" in msg
    assert "tab Teks" in msg


def test_gemini_extractor_uses_header_auth_and_fallback(monkeypatch) -> None:
    import httpx
    from app.pipelines.nlp_report import extractor, transcriber

    dummy_key = "AIzaDummySecretKey1234567890"
    calls: list[tuple[str, dict]] = []

    monkeypatch.setattr(transcriber.time, "sleep", lambda _: None)

    def fake_post(url: str, headers=None, json=None, timeout=None):
        calls.append((url, headers or {}))
        if "gemini-2.5-flash:" in url:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": '{"session_summary": "Baik", "students": []}'}
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    parsed = extractor._call_gemini(
        system_prompt="sys",
        user_prompt="usr",
        api_key=dummy_key,
        model_name="gemini-2.5-flash",
    )

    assert parsed["session_summary"] == "Baik"
    assert len(calls) == 3
    for url, headers in calls:
        assert "key=" not in url
        assert headers.get("x-goog-api-key") == dummy_key
