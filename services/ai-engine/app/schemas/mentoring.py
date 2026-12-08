from datetime import date, datetime
from typing import Optional
import uuid

from pydantic import BaseModel, Field


class WeekOut(BaseModel):
    id: uuid.UUID
    academic_year: str
    week_number: int
    start_date: date
    end_date: date

    model_config = {"from_attributes": True}


class MaterialCreate(BaseModel):
    week_id: uuid.UUID
    grade_level: str = Field(..., min_length=2, max_length=20)
    title: str = Field(..., min_length=3, max_length=200)
    key_objectives: str = Field(..., min_length=5)
    file_url: Optional[str] = None


class MaterialOut(BaseModel):
    id: uuid.UUID
    week_id: uuid.UUID
    week_number: Optional[int] = None
    grade_level: str
    title: str
    key_objectives: str
    file_url: Optional[str] = None
    created_at: datetime


class StudentOut(BaseModel):
    id: uuid.UUID
    nis: str
    full_name: str
    aliases: list[str] = []
    group_id: Optional[uuid.UUID] = None

    model_config = {"from_attributes": True}


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    grade_level: str
    academic_year: str
    mentor_id: Optional[uuid.UUID] = None
    mentor_name: Optional[str] = None
    students: list[StudentOut] = []


class AttendanceRecordOut(BaseModel):
    session_id: uuid.UUID
    week_id: uuid.UUID
    week_number: int
    group_id: uuid.UUID
    group_name: str
    grade_level: str
    mentor_id: uuid.UUID
    mentor_name: str
    session_date: datetime
    location_note: Optional[str] = None
    mentor_present: bool
    report_status: str


class MentorAttendanceUpdate(BaseModel):
    mentor_present: bool = True
    location_note: Optional[str] = Field(default=None, max_length=120)
    session_date: Optional[datetime] = None


class YaumiyahCellItem(BaseModel):
    item_code: str
    item_label: str
    day_index: int
    day_label: str
    ai_status: str
    ai_confidence: float
    final_status: str


class SubmissionSummaryOut(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    week_id: uuid.UUID
    status: str
    warped_image_url: Optional[str] = None
    cells: list[YaumiyahCellItem] = []


class StudentProgressOut(BaseModel):
    id: Optional[uuid.UUID] = None
    student_id: Optional[uuid.UUID] = None
    student_name: str
    nis: str
    mentioned_name: Optional[str] = None
    mentioned_in_report: bool = True
    attendance: str
    comprehension_score: Optional[int] = None
    attitude_notes: Optional[str] = None
    sentiment: str
    ambiguous_entity: bool = False
    candidate_student_ids: list[str] = []
    evidence_quote: str = ""
    status: str


class MentorSessionDetailOut(BaseModel):
    week: WeekOut
    group: GroupOut
    material: Optional[MaterialOut] = None
    session_id: Optional[uuid.UUID] = None
    mentor_present: bool = True
    location_note: Optional[str] = None
    report_status: str = "not_submitted"
    audio_file_url: Optional[str] = None
    transcript_text: Optional[str] = None
    session_summary: Optional[str] = None
    submissions: list[SubmissionSummaryOut] = []
    student_progress: list[StudentProgressOut] = []
