from datetime import date, datetime
from typing import Any, Optional
import uuid

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    JSON,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


JSONVariant = JSONB().with_variant(JSON(), "sqlite")
TextArrayVariant = ARRAY(Text()).with_variant(JSON(), "sqlite")

UserRoleEnum = Enum(
    "master_admin", "admin_sekolah", "mentor", "wali_siswa", name="user_role", create_type=False
).with_variant(String(30), "sqlite")
InstitutionTypeEnum = Enum(
    "sd", "smp", "sma", "sekolah_terpadu", "kampus", "umum", name="institution_type", create_type=False
).with_variant(String(30), "sqlite")
JobStatusEnum = Enum(
    "queued", "processing", "needs_review", "verified", "failed", name="job_status", create_type=False
).with_variant(String(30), "sqlite")
CellStatusEnum = Enum(
    "done", "missed", "ambiguous", name="cell_status", create_type=False
).with_variant(String(20), "sqlite")
AttendanceEnum = Enum(
    "hadir", "izin", "sakit", "alpa", name="attendance_type", create_type=False
).with_variant(String(20), "sqlite")
SentimentEnum = Enum(
    "positif", "netral", "butuh_perhatian", name="sentiment_type", create_type=False
).with_variant(String(30), "sqlite")


class Institution(Base):
    __tablename__ = "institutions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    type: Mapped[str] = mapped_column(InstitutionTypeEnum, default="sekolah_terpadu", nullable=False)
    city: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    yaumiyah_mode: Mapped[str] = mapped_column(String(20), default="paper", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(UserRoleEnum, nullable=False)
    institution_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("institutions.id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    institution: Mapped[Optional["Institution"]] = relationship("Institution", foreign_keys=[institution_id])


class MentoringGroup(Base):
    __tablename__ = "mentoring_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("institutions.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    grade_level: Mapped[str] = mapped_column(String(20), nullable=False)
    mentor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True)
    academic_year: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    mentor: Mapped[Optional["User"]] = relationship("User", foreign_keys=[mentor_id])
    students: Mapped[list["Student"]] = relationship("Student", back_populates="group")


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (UniqueConstraint("institution_id", "nis", name="uq_students_institution_nis"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("institutions.id"), nullable=False
    )
    nis: Mapped[str] = mapped_column(String(30), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    aliases: Mapped[list[str]] = mapped_column(TextArrayVariant, default=list)
    group_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("mentoring_groups.id"), nullable=True
    )
    guardian_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    group: Mapped[Optional["MentoringGroup"]] = relationship("MentoringGroup", back_populates="students")


class AcademicWeek(Base):
    __tablename__ = "academic_weeks"
    __table_args__ = (
        UniqueConstraint("institution_id", "academic_year", "week_number", name="uq_academic_weeks_inst_year_num"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("institutions.id"), nullable=False
    )
    academic_year: Mapped[str] = mapped_column(String(20), nullable=False)
    week_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)


class WeeklyMaterial(Base):
    __tablename__ = "weekly_materials"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("institutions.id"), nullable=False
    )
    week_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("academic_weeks.id", ondelete="CASCADE"), nullable=False
    )
    grade_level: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    key_objectives: Mapped[str] = mapped_column(Text, nullable=False)
    file_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    uploaded_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MentoringSession(Base):
    __tablename__ = "mentoring_sessions"
    __table_args__ = (UniqueConstraint("group_id", "week_id", name="uq_session_group_week"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("mentoring_groups.id"), nullable=False)
    week_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("academic_weeks.id"), nullable=False)
    mentor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False)
    session_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location_note: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    mentor_present: Mapped[bool] = mapped_column(Boolean, default=True)
    raw_report_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    audio_file_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transcript_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    report_status: Mapped[str] = mapped_column(JobStatusEnum, default="queued")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class YaumiyahItem(Base):
    __tablename__ = "yaumiyah_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)


class YaumiyahSubmission(Base):
    __tablename__ = "yaumiyah_submissions"
    __table_args__ = (UniqueConstraint("student_id", "week_id", name="uq_submission_student_week"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("students.id"), nullable=False)
    week_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("academic_weeks.id"), nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False)
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    warped_image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(JobStatusEnum, default="queued")
    raw_ai_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONVariant, nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class YaumiyahDetail(Base):
    __tablename__ = "yaumiyah_details"
    __table_args__ = (UniqueConstraint("submission_id", "item_id", "day_of_week", name="uq_detail_sub_item_day"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    submission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("yaumiyah_submissions.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[int] = mapped_column(Integer, ForeignKey("yaumiyah_items.id"), nullable=False)
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    ai_status: Mapped[str] = mapped_column(CellStatusEnum, nullable=False)
    ai_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    final_status: Mapped[str] = mapped_column(CellStatusEnum, nullable=False)


class StudentWeeklyProgress(Base):
    __tablename__ = "student_weekly_progress"
    __table_args__ = (UniqueConstraint("student_id", "week_id", name="uq_progress_student_week"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("mentoring_sessions.id", ondelete="CASCADE"), nullable=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("students.id"), nullable=False)
    week_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("academic_weeks.id"), nullable=False)
    attendance: Mapped[str] = mapped_column(AttendanceEnum, default="hadir")
    comprehension_score: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    attitude_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sentiment: Mapped[str] = mapped_column(SentimentEnum, default="netral")
    ambiguous_entity: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(JobStatusEnum, default="needs_review")
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AiJob(Base):
    __tablename__ = "ai_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_type: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(JobStatusEnum, default="queued")
    payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONVariant, nullable=True)
    result: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONVariant, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AiEvaluationLog(Base):
    __tablename__ = "ai_evaluation_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    module: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    raw_ai_output: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False)
    human_verified_output: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
