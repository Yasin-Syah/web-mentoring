from typing import Optional
import uuid
from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class InstitutionBriefOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    type: str
    city: Optional[str] = None
    yaumiyah_mode: str = "paper"

    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    role: str
    institution_id: Optional[uuid.UUID] = None
    institution: Optional[InstitutionBriefOut] = None

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PublicAccountOut(BaseModel):
    full_name: str
    email: str
    role: str
    group_label: str
    institution_id: Optional[uuid.UUID] = None
    institution_name: str
    institution_type: Optional[str] = None
