import re
from typing import Sequence

from app.pipelines.nlp_report.schemas import (
    AttendanceType,
    RosterStudentContext,
    SentimentType,
    SessionExtractionResult,
    StudentProgressExtraction,
)


def _find_matching_students_for_name(
    mentioned_name: str,
    roster: Sequence[RosterStudentContext],
) -> list[str]:
    needle = mentioned_name.strip().lower()
    if not needle:
        return []
    matches: list[str] = []
    for student in roster:
        candidates = [student.full_name.lower(), *[a.lower() for a in student.aliases if a]]
        name_parts = [re.sub(r"[^a-z0-9\-]", "", p.lower()) for p in student.full_name.split()]
        all_forms = set(candidates + [p for p in name_parts if len(p) >= 3])
        if needle in all_forms:
            matches.append(student.student_id)
    return matches


def postprocess_extraction(
    result: SessionExtractionResult,
    roster: Sequence[RosterStudentContext],
    transcript: str = "",
) -> SessionExtractionResult:
    """Validate student_ids against roster, flag ambiguous aliases, and fill unmentioned students."""
    valid_ids = {s.student_id for s in roster}
    roster_map = {s.student_id: s for s in roster}

    normalized: list[StudentProgressExtraction] = []
    seen_resolved_ids: set[str] = set()
    candidate_ids_in_ambiguous: set[str] = set()

    for entry in result.students:
        sid = entry.student_id if entry.student_id in valid_ids else None
        is_ambiguous = bool(entry.ambiguous_entity)
        candidates = [cid for cid in entry.candidate_student_ids if cid in valid_ids]

        # Re-check alias collisions against roster when not already flagged
        alias_hits = _find_matching_students_for_name(entry.mentioned_name, roster)
        if len(alias_hits) > 1 and not sid:
            is_ambiguous = True
            candidates = list(dict.fromkeys(candidates + alias_hits))
        elif len(alias_hits) == 1 and sid is None and not is_ambiguous:
            sid = alias_hits[0]

        if is_ambiguous:
            sid = None
            if not candidates and alias_hits:
                candidates = alias_hits
            candidate_ids_in_ambiguous.update(candidates)

        if sid is not None:
            if sid in seen_resolved_ids:
                continue
            seen_resolved_ids.add(sid)

        score = None if entry.attendance in {AttendanceType.IZIN, AttendanceType.SAKIT, AttendanceType.ALPA} else entry.comprehension_score
        evidence = entry.evidence_quote.strip()
        if not evidence and transcript and entry.mentioned_name:
            for sent in re.split(r"[.!?\n]+", transcript):
                if entry.mentioned_name.lower() in sent.lower():
                    evidence = sent.strip()
                    break

        normalized.append(
            StudentProgressExtraction(
                student_id=sid,
                mentioned_name=entry.mentioned_name,
                mentioned_in_report=entry.mentioned_in_report,
                attendance=entry.attendance,
                comprehension_score=score,
                attitude_notes=entry.attitude_notes,
                sentiment=entry.sentiment,
                ambiguous_entity=is_ambiguous,
                candidate_student_ids=candidates,
                evidence_quote=evidence,
            )
        )

    # Add unmentioned roster students without inventing scores
    covered_ids = seen_resolved_ids | candidate_ids_in_ambiguous
    for student in roster:
        if student.student_id in covered_ids:
            continue
        roster_student = roster_map[student.student_id]
        normalized.append(
            StudentProgressExtraction(
                student_id=roster_student.student_id,
                mentioned_name=roster_student.full_name,
                mentioned_in_report=False,
                attendance=AttendanceType.HADIR,
                comprehension_score=None,
                attitude_notes="Belum disebut dalam laporan mentor.",
                sentiment=SentimentType.NETRAL,
                ambiguous_entity=False,
                candidate_student_ids=[],
                evidence_quote="",
            )
        )

    return SessionExtractionResult(
        session_summary=result.session_summary,
        students=normalized,
    )
