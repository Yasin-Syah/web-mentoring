import json
import re
from typing import Any, Sequence

import httpx

from app.core.config import get_settings
from app.pipelines.nlp_report.schemas import (
    AttendanceType,
    RosterStudentContext,
    SentimentType,
    SessionExtractionResult,
    StudentProgressExtraction,
)

_ABSENT_PATTERNS: list[tuple[AttendanceType, tuple[str, ...]]] = [
    (AttendanceType.SAKIT, ("sakit", "demam", "dirawat", "kurang sehat", "flu")),
    (AttendanceType.IZIN, ("izin", "ijin", "berhalangan", "acara keluarga", "pulang awal", "pamit")),
    (AttendanceType.ALPA, ("alpa", "alfa", "tanpa keterangan", "bolos", "tidak hadir tanpa kabar", "absen tanpa")),
]

_POSITIVE_CUES = (
    "sangat paham",
    "paham sekali",
    "sangat-sangat baik",
    "sangat baik",
    "sangat positif",
    "cukup paham",
    "sudah paham",
    "siswa paham",
    "semua paham",
    "berjalan dengan baik",
    "berjalan baik",
    "sangat aktif",
    "aktif",
    "antusias",
    "bagus",
    "baik sekali",
    "lancar",
    "semangat",
    "hafal",
    "tertib",
    "alhamdulillah",
    "menonjol",
    "rajin",
    "khusyuk",
    "membantu",
    "santun",
    "positif",
)

_NEGATIVE_CUES = (
    "kurang fokus",
    "tidak fokus",
    "kurang baik",
    "tidak baik",
    "kurang sopan",
    "kurang santun",
    "kurang kondusif",
    "ngobrol",
    "mengobrol",
    "bercanda",
    "mengantuk",
    "ngantuk",
    "kesulitan",
    "belum paham",
    "kurang paham",
    "tidak paham",
    "belum memahami",
    "susah",
    "perlu perhatian",
    "butuh perhatian",
    "butuh bimbingan",
    "tertinggal",
    "kurang tertib",
    "belum hafal",
    "pasif",
    "kurang semangat",
    "tegur",
)


def _resolve_provider(explicit_provider: str | None = None) -> str:
    settings = get_settings()
    choice = (explicit_provider or settings.LLM_PROVIDER or "auto").lower().strip()
    if choice != "auto":
        return choice
    if settings.GEMINI_API_KEY:
        return "gemini"
    if settings.OPENAI_API_KEY or settings.LLM_API_KEY:
        return "openai"
    if settings.OLLAMA_BASE_URL:
        return "ollama"
    return "local_heuristic"


def _build_extraction_prompts(
    transcript: str,
    roster: Sequence[RosterStudentContext],
    material_title: str,
    material_objectives: str,
) -> tuple[str, str]:
    roster_json = json.dumps([s.model_dump() for s in roster], ensure_ascii=False, indent=2)
    system_prompt = (
        "Anda adalah asisten ekstraksi data mentoring Islami Sekolah Alam Purwakarta.\n"
        "Tugas Anda: mengekstrak progres tiap siswa dari transkrip laporan lisan/teks mentor "
        "menjadi JSON valid yang sesuai skema SessionExtractionResult.\n"
        "Aturan wajib:\n"
        "1. Cocokkan nama/panggilan di transkrip dengan roster (full_name dan aliases).\n"
        "2. Jika satu panggilan cocok dengan lebih dari satu siswa tanpa kejelasan, "
        "set student_id=null, ambiguous_entity=true, dan isi candidate_student_ids.\n"
        "3. Jika siswa izin/sakit/alpa, comprehension_score wajib null.\n"
        "4. PERNYATAAN KOLEKTIF / SELURUH KELOMPOK: Jika mentor menyebut pernyataan umum "
        "untuk seluruh kelompok (misalnya 'semua hadir', 'seluruh siswa hadir kecuali X', "
        "'semua siswa paham', 'semuanya sangat baik', 'mentoring berjalan dengan baik'), "
        "terapkan status kehadiran, pemahaman, dan sentimen kolektif tersebut ke SELURUH siswa "
        "dalam roster kecuali yang dikecualikan secara eksplisit ('kecuali', 'terkecuali', "
        "'selain', 'akan tetapi', 'namun', 'hanya'). Untuk siswa yang tercakup pernyataan "
        "kolektif, set mentioned_in_report=true, isi comprehension_score (4 untuk paham/baik, "
        "5 untuk sangat paham/sangat baik), isi attitude_notes singkat yang positif/konstruktif, "
        "dan isi evidence_quote dengan kalimat kolektif dari transkrip.\n"
        "5. PENGECUALIAN PARSIAL: Jika suatu siswa hanya dikecualikan pada aspek tertentu "
        "(misalnya 'semua siswa paham, akan tetapi sikap Zayd kurang baik'), tetap pertahankan "
        "aspek umum yang tidak disangkal (misalnya tetap attendance='hadir' dan "
        "comprehension_score=4), lalu ubah aspek yang dikecualikan (sentiment='butuh_perhatian' "
        "dan attitude_notes sesuai catatan mentor).\n"
        "6. Hanya biarkan siswa tidak disebut (atau mentioned_in_report=false, "
        "comprehension_score=null) apabila transkrip sama sekali tidak memuat pernyataan "
        "kolektif maupun menyebut namanya.\n"
        "7. Isi evidence_quote dengan kutipan persis dari transkrip.\n"
        "Keluarkan HANYA objek JSON valid tanpa markdown."
    )
    user_prompt = (
        f"Materi Pekan Ini: {material_title}\n"
        f"Target Capaian Materi: {material_objectives}\n\n"
        f"Roster Siswa:\n{roster_json}\n\n"
        f"Transkrip / Laporan Mentor:\n\"\"\"\n{transcript}\n\"\"\"\n\n"
        "Kembalikan JSON dengan struktur:\n"
        '{"session_summary": "...", "students": [{"student_id": "...|null", "mentioned_name": "...", '
        '"mentioned_in_report": true, "attendance": "hadir|izin|sakit|alpa", '
        '"comprehension_score": 1..5|null, "attitude_notes": "...", '
        '"sentiment": "positif|netral|butuh_perhatian", "ambiguous_entity": false, '
        '"candidate_student_ids": [], "evidence_quote": "..."}]}'
    )
    return system_prompt, user_prompt


def _parse_json_payload(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end >= start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _call_gemini(
    system_prompt: str,
    user_prompt: str,
    api_key: str,
    model_name: str = "gemini-2.5-flash",
) -> dict[str, Any]:
    body = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    candidates = [model_name]
    if "gemini-2.5-flash-lite" not in candidates:
        candidates.append("gemini-2.5-flash-lite")

    last_exc: Exception | None = None
    for candidate in candidates:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{candidate}:generateContent?key={api_key}"
        )
        resp = httpx.post(url, json=body, timeout=45.0)
        if resp.status_code == 404 and candidate != candidates[-1]:
            last_exc = httpx.HTTPStatusError("404 Not Found", request=resp.request, response=resp)
            continue
        resp.raise_for_status()
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return _parse_json_payload(text)

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("Tidak ada model Gemini yang tersedia")


def _call_openai(system_prompt: str, user_prompt: str, api_key: str) -> dict[str, Any]:
    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"}
    body = {
        "model": "gpt-4o-mini",
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    resp = httpx.post(url, headers=headers, json=body, timeout=45.0)
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"]["content"]
    return _parse_json_payload(text)


def _call_ollama(system_prompt: str, user_prompt: str, base_url: str, model: str) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/api/chat"
    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    resp = httpx.post(url, json=body, timeout=60.0)
    resp.raise_for_status()
    text = resp.json()["message"]["content"]
    return _parse_json_payload(text)


def _student_match_terms(student: RosterStudentContext) -> list[str]:
    terms: list[str] = [student.full_name.strip()]
    for alias in student.aliases:
        if alias and alias.strip():
            terms.append(alias.strip())
    for part in student.full_name.split():
        cleaned = re.sub(r"[^a-zA-Z0-9\-]", "", part)
        if len(cleaned) >= 3 and cleaned.lower() not in {"bin", "binti", "muhammad", "putri", "nurul", "al"}:
            terms.append(cleaned)
    # Deduplicate preserving longest-first priority
    seen: set[str] = set()
    ordered: list[str] = []
    for t in sorted(terms, key=len, reverse=True):
        tl = t.lower()
        if tl not in seen:
            seen.add(tl)
            ordered.append(t)
    return ordered


def _split_clauses(transcript: str) -> list[str]:
    raw_sentences = [s.strip() for s in re.split(r"[.!?\n]+", transcript) if s.strip()]
    clauses: list[str] = []
    splitter = re.compile(
        r"(?:,\s*(?:sedangkan|sementara|lalu|terus|kemudian|kalau|adapun)\b|\b(?:sedangkan|sementara itu|adapun)\b|\b(?=untuk\s+kelasnya\b))",
        flags=re.IGNORECASE,
    )
    for sent in raw_sentences:
        parts = [p.strip(" ,;") for p in splitter.split(sent) if p.strip(" ,;")]
        clauses.extend(parts if parts else [sent])
    return clauses


def _infer_attendance(text_lower: str) -> AttendanceType:
    for att_type, keywords in _ABSENT_PATTERNS:
        if any(re.search(rf"\b{re.escape(kw)}\b", text_lower) for kw in keywords):
            return att_type
    return AttendanceType.HADIR


def _infer_sentiment_and_score(text_lower: str, attendance: AttendanceType) -> tuple[SentimentType, int | None]:
    if attendance != AttendanceType.HADIR:
        if attendance == AttendanceType.SAKIT:
            return SentimentType.BUTUH_PERHATIAN, None
        if attendance == AttendanceType.ALPA:
            return SentimentType.BUTUH_PERHATIAN, None
        return SentimentType.NETRAL, None

    neg_hits = sum(1 for cue in _NEGATIVE_CUES if cue in text_lower)
    pos_text = text_lower
    for cue in _NEGATIVE_CUES:
        pos_text = pos_text.replace(cue, " ")
    pos_hits = sum(1 for cue in _POSITIVE_CUES if cue in pos_text)

    if neg_hits > pos_hits:
        score = 2 if neg_hits >= 2 or any(k in text_lower for k in ("belum paham", "kesulitan", "pasif")) else 3
        return SentimentType.BUTUH_PERHATIAN, score
    if pos_hits > neg_hits:
        strong = any(
            k in text_lower
            for k in (
                "sangat paham",
                "paham sekali",
                "sangat-sangat baik",
                "sangat baik",
                "sangat positif",
                "sangat aktif",
                "baik sekali",
                "menonjol",
                "hafal",
            )
        )
        return SentimentType.POSITIF, (5 if strong or pos_hits >= 2 else 4)
    return SentimentType.NETRAL, 3


_COLLECTIVE_RE = re.compile(
    r"\b(semuanya|semua\s+(?:siswa|anak|murid)|seluruhnya|seluruh\s+(?:siswa|anak|murid|kelas)|"
    r"(?:setiap|tiap|siap)\s+(?:siswa|anak|murid)|kelasnya|kelas\s+berjalan|suasana\s+kelas|keseluruhannya)\b",
    flags=re.IGNORECASE,
)
_EXCEPTION_RE = re.compile(r"\b(terkecuali|kecuali|selain)\b", flags=re.IGNORECASE)


def _match_tokens_in_text(
    text: str,
    sorted_tokens: Sequence[str],
) -> list[tuple[int, int, str]]:
    text_lower = text.lower()
    matched_spans: list[tuple[int, int, str]] = []
    for tok in sorted_tokens:
        for m in re.finditer(rf"\b{re.escape(tok)}\b", text_lower):
            overlaps = any(not (m.end() <= s_idx or m.start() >= e_idx) for s_idx, e_idx, _ in matched_spans)
            if not overlaps:
                matched_spans.append((m.start(), m.end(), tok))
    return matched_spans


def _heuristic_extract(
    transcript: str,
    roster: Sequence[RosterStudentContext],
    material_title: str,
) -> SessionExtractionResult:
    clauses = _split_clauses(transcript)

    # Map every lowercase alias/name token -> all matching student_ids in roster
    token_to_students: dict[str, list[str]] = {}
    student_by_id = {s.student_id: s for s in roster}
    for s in roster:
        for term in _student_match_terms(s):
            tl = term.lower()
            token_to_students.setdefault(tl, [])
            if s.student_id not in token_to_students[tl]:
                token_to_students[tl].append(s.student_id)

    sorted_tokens = sorted(token_to_students.keys(), key=len, reverse=True)

    # Track per-entity direct mentions and explicit exceptions ("semuanya ... kecuali X")
    entity_clauses: dict[str, list[str]] = {}
    entity_meta: dict[str, tuple[str | None, str, bool, list[str]]] = {}
    excepted_overrides: dict[str, dict[str, Any]] = {}

    has_collective_statement = False
    group_default_sentiment = SentimentType.NETRAL
    group_default_score: int | None = None
    group_evidence_quotes: list[str] = []

    for clause in clauses:
        clause_lower = clause.lower()
        is_collective = bool(_COLLECTIVE_RE.search(clause_lower))
        exc_match = _EXCEPTION_RE.search(clause_lower)

        if is_collective:
            has_collective_statement = True
            group_evidence_quotes.append(clause)

        if exc_match:
            base_part = clause[: exc_match.start()].strip(" ,;")
            exc_part = clause[exc_match.end() :].strip(" ,;")
            base_lower = base_part.lower()
            exc_lower = exc_part.lower()

            if is_collective:
                b_sent, b_score = _infer_sentiment_and_score(base_lower, AttendanceType.HADIR)
                if b_sent == SentimentType.POSITIF:
                    group_default_sentiment = SentimentType.POSITIF
                    group_default_score = max(group_default_score or 0, b_score or 4)

            # Students named in base_part (before kecuali) are evaluated normally
            for start_i, end_i, tok in _match_tokens_in_text(base_part, sorted_tokens):
                candidates = token_to_students[tok]
                if len(candidates) == 1:
                    sid = candidates[0]
                    key = f"student:{sid}"
                    entity_clauses.setdefault(key, []).append(base_part)
                    entity_meta.setdefault(key, (sid, base_part[start_i:end_i] or tok, False, []))
                else:
                    key = f"ambiguous:{tok}"
                    entity_clauses.setdefault(key, []).append(base_part)
                    entity_meta.setdefault(key, (None, tok.title(), True, list(candidates)))

            # Students named in exc_part (after kecuali) receive the inverse of base_part
            for start_i, end_i, tok in _match_tokens_in_text(exc_part, sorted_tokens):
                candidates = token_to_students[tok]
                raw_name = exc_part[start_i:end_i] or tok
                if len(candidates) == 1:
                    sid = candidates[0]
                    key = f"student:{sid}"
                    entity_clauses.setdefault(key, []).append(clause)
                    entity_meta.setdefault(key, (sid, raw_name, False, []))

                    explicit_absent = _infer_attendance(exc_lower)
                    is_attendance_clause = bool(re.search(r"\b(hadir|datang|masuk)\b", base_lower)) and not any(
                        cue in base_lower for cue in ("paham", "pemahaman", "baik", "bagus", "aktif", "positif")
                    )
                    if is_attendance_clause:
                        att = explicit_absent if explicit_absent != AttendanceType.HADIR else AttendanceType.ALPA
                        excepted_overrides[sid] = {
                            "attendance": att,
                            "comprehension_score": None,
                            "sentiment": SentimentType.NETRAL if att == AttendanceType.IZIN else SentimentType.BUTUH_PERHATIAN,
                            "notes": f"Siswa tercatat {att.value} (pengecualian dari pernyataan kehadiran kelompok).",
                        }
                    else:
                        excepted_overrides[sid] = {
                            "attendance": AttendanceType.HADIR,
                            "comprehension_score": 2,
                            "sentiment": SentimentType.BUTUH_PERHATIAN,
                            "notes": f"Perlu pendampingan tambahan pada pemahaman materi {material_title} (pengecualian dari capaian kelompok).",
                        }
                else:
                    key = f"ambiguous:{tok}"
                    entity_clauses.setdefault(key, []).append(clause)
                    entity_meta.setdefault(key, (None, tok.title(), True, list(candidates)))
            continue

        # Normal (non-exception) clause
        matched_spans = _match_tokens_in_text(clause, sorted_tokens)
        if is_collective and not matched_spans:
            c_sent, c_score = _infer_sentiment_and_score(clause_lower, AttendanceType.HADIR)
            if c_sent == SentimentType.POSITIF:
                group_default_sentiment = SentimentType.POSITIF
                group_default_score = max(group_default_score or 0, c_score or 4)
            elif c_sent == SentimentType.BUTUH_PERHATIAN and group_default_sentiment == SentimentType.NETRAL:
                group_default_sentiment = SentimentType.BUTUH_PERHATIAN
                group_default_score = c_score

        for start_i, end_i, tok in matched_spans:
            candidates = token_to_students[tok]
            if len(candidates) == 1:
                sid = candidates[0]
                key = f"student:{sid}"
                entity_clauses.setdefault(key, []).append(clause)
                entity_meta.setdefault(key, (sid, clause[start_i:end_i] or tok, False, []))
            else:
                key = f"ambiguous:{tok}"
                entity_clauses.setdefault(key, []).append(clause)
                entity_meta.setdefault(key, (None, tok.title(), True, list(candidates)))

    extracted_students: list[StudentProgressExtraction] = []
    seen_sids: set[str] = set()
    ambiguous_candidates: set[str] = set()

    for key, quotes in entity_clauses.items():
        sid, mentioned_name, is_ambiguous, candidates = entity_meta[key]
        combined_text = ". ".join(quotes)
        combined_lower = combined_text.lower()

        if sid and sid in excepted_overrides:
            ov = excepted_overrides[sid]
            attendance = ov["attendance"]
            sentiment = ov["sentiment"]
            score = ov["comprehension_score"]
            notes = ov["notes"]
        else:
            attendance = _infer_attendance(combined_lower)
            sentiment, score = _infer_sentiment_and_score(combined_lower, attendance)
            if attendance != AttendanceType.HADIR:
                notes = f"Siswa tercatat {attendance.value} berdasarkan laporan mentor."
            elif sentiment == SentimentType.POSITIF:
                notes = f"Menunjukkan pemahaman dan sikap positif pada materi {material_title}."
            elif sentiment == SentimentType.BUTUH_PERHATIAN:
                notes = "Memerlukan pendampingan tambahan terkait fokus dan pemahaman materi."
            else:
                notes = "Mengikuti kegiatan mentoring dengan cukup baik."

        if is_ambiguous:
            ambiguous_candidates.update(candidates)
            candidate_names = ", ".join(student_by_id[c].full_name for c in candidates if c in student_by_id)
            notes = f"Panggilan '{mentioned_name}' merujuk lebih dari satu siswa ({candidate_names}). {notes}"
        elif sid:
            seen_sids.add(sid)

        extracted_students.append(
            StudentProgressExtraction(
                student_id=sid,
                mentioned_name=mentioned_name,
                mentioned_in_report=True,
                attendance=attendance,
                comprehension_score=score,
                attitude_notes=notes,
                sentiment=sentiment,
                ambiguous_entity=is_ambiguous,
                candidate_student_ids=candidates,
                evidence_quote=combined_text[:300],
            )
        )

    # Propagate collective group statement to remaining roster students not individually named
    if has_collective_statement:
        collective_quote = "; ".join(dict.fromkeys(group_evidence_quotes))[:300]
        eff_score = group_default_score if group_default_score is not None else (
            4 if group_default_sentiment == SentimentType.POSITIF else 3
        )
        for s in roster:
            if s.student_id in seen_sids or s.student_id in ambiguous_candidates:
                continue
            extracted_students.append(
                StudentProgressExtraction(
                    student_id=s.student_id,
                    mentioned_name=s.full_name,
                    mentioned_in_report=True,
                    attendance=AttendanceType.HADIR,
                    comprehension_score=eff_score,
                    attitude_notes=(
                        f"Mengikuti pernyataan kolektif mentor: baik & positif pada materi {material_title}."
                        if group_default_sentiment == SentimentType.POSITIF
                        else "Mengikuti pernyataan kehadiran/progres kolektif kelompok."
                    ),
                    sentiment=group_default_sentiment,
                    ambiguous_entity=False,
                    candidate_student_ids=[],
                    evidence_quote=collective_quote,
                )
            )

    summary = (
        clauses[0]
        if clauses
        else f"Laporan sesi mentoring materi {material_title}."
    )
    return SessionExtractionResult(
        session_summary=summary,
        students=extracted_students,
    )


def extract_session_progress(
    transcript: str,
    roster: Sequence[RosterStudentContext],
    material_title: str,
    material_objectives: str,
    provider: str | None = None,
) -> tuple[SessionExtractionResult, str]:
    """Extract structured SessionExtractionResult via configured LLM or offline Indonesian heuristic."""
    settings = get_settings()
    chosen_provider = _resolve_provider(provider)
    system_prompt, user_prompt = _build_extraction_prompts(
        transcript=transcript,
        roster=roster,
        material_title=material_title,
        material_objectives=material_objectives,
    )

    if chosen_provider == "gemini" and settings.GEMINI_API_KEY:
        try:
            payload = _call_gemini(
                system_prompt,
                user_prompt,
                settings.GEMINI_API_KEY,
                model_name=settings.GEMINI_ASR_MODEL,
            )
            return SessionExtractionResult.model_validate(payload), "gemini"
        except Exception:
            pass

    if chosen_provider == "openai":
        api_key = settings.OPENAI_API_KEY or settings.LLM_API_KEY
        if api_key:
            try:
                payload = _call_openai(system_prompt, user_prompt, api_key)
                return SessionExtractionResult.model_validate(payload), "openai"
            except Exception:
                pass

    if chosen_provider == "ollama" and settings.OLLAMA_BASE_URL:
        try:
            payload = _call_ollama(
                system_prompt,
                user_prompt,
                settings.OLLAMA_BASE_URL,
                settings.OLLAMA_MODEL,
            )
            return SessionExtractionResult.model_validate(payload), "ollama"
        except Exception:
            pass

    return _heuristic_extract(transcript, roster, material_title), "local_heuristic"
