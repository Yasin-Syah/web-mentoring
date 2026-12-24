from datetime import date, datetime
from typing import Literal, Optional
import uuid

from pydantic import BaseModel, Field

YaumiyahModeLiteral = Literal["paper", "web_daily", "hybrid"]


class InstitutionSettingsOut(BaseModel):
    institution_id: uuid.UUID
    code: str
    name: str
    type: str
    city: Optional[str] = None
    yaumiyah_mode: YaumiyahModeLiteral


class InstitutionSettingsUpdate(BaseModel):
    yaumiyah_mode: YaumiyahModeLiteral


class WeekOut(BaseModel):
    id: uuid.UUID
    academic_year: str
    week_number: int
    start_date: date
    end_date: date

    model_config = {"from_attributes": True}


class WeekCreate(BaseModel):
    academic_year: str = Field(default="2026/2027-Ganjil", min_length=4, max_length=20)
    week_number: int = Field(..., ge=1, le=53)
    start_date: date
    end_date: date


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
    yaumiyah_mode: str = "paper"
    session_id: Optional[uuid.UUID] = None
    mentor_present: bool = True
    location_note: Optional[str] = None
    report_status: str = "not_submitted"
    audio_file_url: Optional[str] = None
    transcript_text: Optional[str] = None
    session_summary: Optional[str] = None
    submissions: list[SubmissionSummaryOut] = []
    student_progress: list[StudentProgressOut] = []


class MentorOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime
    group_count: int = 0
    group_names: list[str] = []


class MentorCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=150)
    password: str = Field(..., min_length=6, max_length=100)


class MentorUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    email: Optional[str] = Field(default=None, min_length=5, max_length=150)
    password: Optional[str] = Field(default=None, min_length=6, max_length=100)
    is_active: Optional[bool] = None


class GroupCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    grade_level: str = Field(..., min_length=2, max_length=20)
    academic_year: str = Field(default="2026/2027-Ganjil", min_length=4, max_length=20)
    mentor_id: Optional[uuid.UUID] = None


class GroupUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    grade_level: Optional[str] = Field(default=None, min_length=2, max_length=20)
    academic_year: Optional[str] = Field(default=None, min_length=4, max_length=20)
    mentor_id: Optional[uuid.UUID] = None
    clear_mentor: bool = False


class AdminStudentOut(BaseModel):
    id: uuid.UUID
    nis: str
    full_name: str
    aliases: list[str] = []
    group_id: Optional[uuid.UUID] = None
    group_name: Optional[str] = None
    grade_level: Optional[str] = None
    is_active: bool = True
    guardian_user_id: Optional[uuid.UUID] = None
    guardian_email: Optional[str] = None
    guardian_full_name: Optional[str] = None


class StudentCreate(BaseModel):
    nis: str = Field(..., min_length=2, max_length=30)
    full_name: str = Field(..., min_length=2, max_length=120)
    aliases: list[str] = Field(default_factory=list)
    group_id: Optional[uuid.UUID] = None
    is_active: bool = True
    account_email: Optional[str] = None
    account_password: Optional[str] = None


class StudentUpdate(BaseModel):
    nis: Optional[str] = Field(default=None, min_length=2, max_length=30)
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    aliases: Optional[list[str]] = None
    group_id: Optional[uuid.UUID] = None
    clear_group: bool = False
    is_active: Optional[bool] = None
    account_email: Optional[str] = None
    account_password: Optional[str] = None


class YaumiyahItemOut(BaseModel):
    code: str
    label: str
    category: str
    sort_order: int


class DailyMutabaahItemIn(BaseModel):
    item_code: str
    status: Literal["done", "missed"]


class StudentDailyMutabaahRequest(BaseModel):
    student_id: uuid.UUID
    week_id: uuid.UUID
    day_index: int = Field(..., ge=1, le=7)
    items: list[DailyMutabaahItemIn]


class MentorDailyMutabaahCellIn(BaseModel):
    item_code: str
    day_index: int = Field(..., ge=1, le=7)
    final_status: Literal["done", "missed"]


class MentorDailyMutabaahRequest(BaseModel):
    student_id: uuid.UUID
    week_id: uuid.UUID
    cells: list[MentorDailyMutabaahCellIn]
    auto_verify: bool = True


class MyMutabaahInstitutionOut(BaseModel):
    id: uuid.UUID
    name: str
    type: str
    yaumiyah_mode: str


class MyMutabaahOut(BaseModel):
    institution: MyMutabaahInstitutionOut
    students: list[StudentOut] = []
    selected_student_id: Optional[uuid.UUID] = None
    weeks: list[WeekOut] = []
    selected_week: Optional[WeekOut] = None
    items: list[YaumiyahItemOut] = []
    days: list[str] = []
    submission_id: Optional[uuid.UUID] = None
    submission_status: str = "not_submitted"
    cells: list[YaumiyahCellItem] = []
