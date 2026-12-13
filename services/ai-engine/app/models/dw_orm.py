from datetime import date, datetime
from typing import Optional
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.orm import Base


class DimInstitution(Base):
    __tablename__ = "dim_institution"
    __table_args__ = {"schema": "dw"}

    institution_sk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    institution_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    type: Mapped[str] = mapped_column(String(30), nullable=False)
    city: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)


class DimWeek(Base):
    __tablename__ = "dim_week"
    __table_args__ = {"schema": "dw"}

    week_sk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), unique=True, nullable=False)
    institution_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), nullable=True)
    academic_year: Mapped[str] = mapped_column(String(20), nullable=False)
    week_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)


class DimMentor(Base):
    __tablename__ = "dim_mentor"
    __table_args__ = {"schema": "dw"}

    mentor_sk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mentor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), unique=True, nullable=False)
    institution_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), nullable=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)


class DimMaterial(Base):
    __tablename__ = "dim_material"
    __table_args__ = {"schema": "dw"}

    material_sk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    material_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), unique=True, nullable=False)
    institution_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), nullable=True)
    grade_level: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)


class DimStudent(Base):
    __tablename__ = "dim_student"
    __table_args__ = {"schema": "dw"}

    student_sk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    institution_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), nullable=True)
    nis: Mapped[str] = mapped_column(String(30), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    grade_level: Mapped[str] = mapped_column(String(20), nullable=False)
    group_name: Mapped[str] = mapped_column(String(100), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    effective_to: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class FactWeeklyMentoring(Base):
    __tablename__ = "fact_weekly_mentoring"
    __table_args__ = (
        UniqueConstraint("student_sk", "week_sk", name="uq_dw_fact_student_week"),
        {"schema": "dw"},
    )

    fact_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    institution_sk: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("dw.dim_institution.institution_sk"), nullable=True
    )
    student_sk: Mapped[int] = mapped_column(
        Integer, ForeignKey("dw.dim_student.student_sk"), nullable=False
    )
    mentor_sk: Mapped[int] = mapped_column(
        Integer, ForeignKey("dw.dim_mentor.mentor_sk"), nullable=False
    )
    week_sk: Mapped[int] = mapped_column(
        Integer, ForeignKey("dw.dim_week.week_sk"), nullable=False
    )
    material_sk: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("dw.dim_material.material_sk"), nullable=True
    )
    yaumiyah_completion_pct: Mapped[float] = mapped_column(Float, nullable=False)
    mandatory_prayer_pct: Mapped[float] = mapped_column(Float, nullable=False)
    comprehension_score: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    cognitive_behavioral_gap: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    attendance_flag: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    sentiment_score: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    predicted_next_week_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    risk_category: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
