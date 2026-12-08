from datetime import datetime
from typing import Any, Optional
import uuid

from pydantic import BaseModel, Field


class JobAcceptedResponse(BaseModel):
    job_id: uuid.UUID
    reference_id: uuid.UUID
    job_type: str
    status: str
    message: str


class JobStatusOut(BaseModel):
    id: uuid.UUID
    job_type: str
    reference_id: uuid.UUID
    status: str
    payload: Optional[dict[str, Any]] = None
    result: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class OmrCellVerifyItem(BaseModel):
    item_code: str
    day_index: int = Field(..., ge=1, le=7)
    final_status: str = Field(..., pattern="^(done|missed|ambiguous)$")


class OmrVerifyRequest(BaseModel):
    cells: list[OmrCellVerifyItem]


class StudentProgressVerifyItem(BaseModel):
    student_id: uuid.UUID
    attendance: str = Field(..., pattern="^(hadir|izin|sakit|alpa)$")
    comprehension_score: Optional[int] = Field(default=None, ge=1, le=5)
    attitude_notes: Optional[str] = None
    sentiment: str = Field(..., pattern="^(positif|netral|butuh_perhatian)$")


class NlpVerifyRequest(BaseModel):
    transcript_text: Optional[str] = None
    students: list[StudentProgressVerifyItem]
