from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token, get_current_user, verify_password
from app.models.orm import MentoringGroup, User
from app.schemas.auth import LoginRequest, LoginResponse, PublicAccountOut, UserOut

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    normalized_email = str(payload.email).strip().lower()
    user = db.scalar(
        select(User).where(func.lower(User.email) == normalized_email, User.is_active.is_(True))
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau kata sandi salah",
        )
    token = create_access_token(user_id=user.id, role=user.role, email=user.email)
    return LoginResponse(
        access_token=token,
        user=UserOut.model_validate(user),
    )


@router.get("/accounts", response_model=list[PublicAccountOut])
def list_public_accounts(db: Session = Depends(get_db)) -> list[PublicAccountOut]:
    users = db.scalars(
        select(User)
        .where(User.is_active.is_(True), User.role.in_(["admin_sekolah", "mentor"]))
        .order_by(User.full_name.asc())
    ).all()
    groups = db.scalars(
        select(MentoringGroup)
        .where(MentoringGroup.mentor_id.is_not(None))
        .order_by(MentoringGroup.grade_level.asc(), MentoringGroup.name.asc())
    ).all()

    grades_by_mentor: dict = {}
    for group in groups:
        if group.mentor_id is not None:
            grade = (group.grade_level or group.name).strip()
            existing = grades_by_mentor.setdefault(group.mentor_id, [])
            if grade and grade not in existing:
                existing.append(grade)

    admins: list[PublicAccountOut] = []
    mentors: list[PublicAccountOut] = []
    for account in users:
        if account.role == "admin_sekolah":
            admins.append(
                PublicAccountOut(
                    full_name=account.full_name,
                    email=account.email,
                    role=account.role,
                    group_label="Admin Sekolah",
                )
            )
        else:
            grades = grades_by_mentor.get(account.id, [])
            group_label = f"Mentor • {', '.join(grades)}" if grades else "Mentor"
            mentors.append(
                PublicAccountOut(
                    full_name=account.full_name,
                    email=account.email,
                    role=account.role,
                    group_label=group_label,
                )
            )

    return [*admins, *mentors]


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)
