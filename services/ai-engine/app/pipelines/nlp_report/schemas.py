from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class AttendanceType(str, Enum):
    HADIR = "hadir"
    IZIN = "izin"
    SAKIT = "sakit"
    ALPA = "alpa"


class SentimentType(str, Enum):
    POSITIF = "positif"
    NETRAL = "netral"
    BUTUH_PERHATIAN = "butuh_perhatian"


class RosterStudentContext(BaseModel):
    student_id: str
    full_name: str
    aliases: List[str] = Field(default_factory=list)


class StudentProgressExtraction(BaseModel):
    student_id: Optional[str] = Field(
        None,
        description="UUID siswa dari daftar roster. Kosongkan jika nama merujuk lebih dari satu siswa.",
    )
    mentioned_name: str = Field(
        ...,
        description="Nama atau panggilan persis seperti yang disebut mentor dalam laporan.",
    )
    mentioned_in_report: bool = Field(
        True,
        description="False jika siswa ada di roster tetapi tidak dibahas dalam laporan mentor.",
    )
    attendance: AttendanceType = Field(
        AttendanceType.HADIR,
        description="Status kehadiran siswa pada sesi mentoring pekan ini.",
    )
    comprehension_score: Optional[int] = Field(
        None,
        ge=1,
        le=5,
        description="Skor pemahaman materi 1 (sangat kurang) s.d. 5 (sangat paham). Null jika tidak hadir atau tidak dijelaskan.",
    )
    attitude_notes: str = Field(
        ...,
        description="Ringkasan padat (1-2 kalimat) mengenai sikap, adab, partisipasi, atau kendala siswa.",
    )
    sentiment: SentimentType = Field(
        SentimentType.NETRAL,
        description="Klasifikasi kondisi afektif/perilaku siswa: positif, netral, atau butuh_perhatian.",
    )
    ambiguous_entity: bool = Field(
        False,
        description="True jika panggilan di laporan ambigu dan cocok dengan lebih dari satu siswa di roster.",
    )
    candidate_student_ids: List[str] = Field(
        default_factory=list,
        description="Daftar UUID kandidat jika ambiguous_entity bernilai True.",
    )
    evidence_quote: str = Field(
        "",
        description="Kutipan kalimat asli dari transkrip/teks yang mendasari penilaian siswa ini.",
    )

    @field_validator("comprehension_score")
    @classmethod
    def null_score_if_absent(cls, v, info):
        if info.data.get("attendance") in {
            AttendanceType.IZIN,
            AttendanceType.SAKIT,
            AttendanceType.ALPA,
        }:
            return None
        return v


class SessionExtractionResult(BaseModel):
    session_summary: str = Field(
        ...,
        description="Ringkasan umum jalannya sesi mentoring (suasana kelas, kendala cuaca/waktu, dinamika kelompok).",
    )
    students: List[StudentProgressExtraction]
