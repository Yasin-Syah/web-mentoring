from datetime import datetime
from typing import Literal, Optional
import uuid

from pydantic import BaseModel, Field

InstitutionTypeLiteral = Literal["sd", "smp", "sma", "sekolah_terpadu", "kampus", "umum"]
YaumiyahModeLiteral = Literal["paper", "web_daily", "hybrid"]


class InstitutionSummaryOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    type: str
    city: Optional[str] = None
    yaumiyah_mode: str = "paper"
    is_active: bool
    created_at: datetime
    admin_count: int = 0
    mentor_count: int = 0
    group_count: int = 0
    student_count: int = 0


class InstitutionCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=30)
    name: str = Field(..., min_length=3, max_length=150)
    type: InstitutionTypeLiteral = "sekolah_terpadu"
    city: Optional[str] = Field(default=None, max_length=80)
    yaumiyah_mode: YaumiyahModeLiteral = "paper"
    academic_year: str = Field(default="2026/2027-Ganjil", min_length=4, max_length=20)


class InstitutionUpdate(BaseModel):
    code: Optional[str] = Field(default=None, min_length=2, max_length=30)
    name: Optional[str] = Field(default=None, min_length=3, max_length=150)
    type: Optional[InstitutionTypeLiteral] = None
    city: Optional[str] = Field(default=None, max_length=80)
    yaumiyah_mode: Optional[YaumiyahModeLiteral] = None
    is_active: Optional[bool] = None


class MasterAdminUserOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime
    institution_id: Optional[uuid.UUID] = None
    institution_name: Optional[str] = None
    institution_code: Optional[str] = None
    institution_type: Optional[str] = None


class MasterAdminUserCreate(BaseModel):
    institution_id: uuid.UUID
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=150)
    password: str = Field(..., min_length=6, max_length=100)


class MasterAdminUserUpdate(BaseModel):
    institution_id: Optional[uuid.UUID] = None
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    email: Optional[str] = Field(default=None, min_length=5, max_length=150)
    password: Optional[str] = Field(default=None, min_length=6, max_length=100)
    is_active: Optional[bool] = None


class MasterOverviewOut(BaseModel):
    total_institutions: int
    active_institutions: int
    total_schools: int
    total_campuses: int
    total_admins: int
    total_mentors: int
    total_groups: int
    total_students: int
    institutions: list[InstitutionSummaryOut] = []
