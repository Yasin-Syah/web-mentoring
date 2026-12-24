from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token, get_current_user, verify_password
from app.models.orm import Institution, MentoringGroup, Student, User
from app.schemas.auth import (
    InstitutionBriefOut,
    LoginRequest,
    LoginResponse,
    PublicAccountOut,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def _build_user_out(db: Session, user: User) -> UserOut:
    inst_out = None
    if user.institution_id is not None:
        inst = db.scalar(select(Institution).where(Institution.id == user.institution_id))
        if inst is not None:
            inst_out = InstitutionBriefOut.model_validate(inst)
    return UserOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        institution_id=user.institution_id,
        institution=inst_out,
    )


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

    if user.role != "master_admin" and user.institution_id is not None:
        inst = db.scalar(select(Institution).where(Institution.id == user.institution_id))
        if inst is not None and not inst.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Instansi Anda sedang dinonaktifkan. Hubungi Master Admin Pusat.",
            )

    token = create_access_token(
        user_id=user.id,
        role=user.role,
        email=user.email,
        institution_id=user.institution_id,
    )
    return LoginResponse(
        access_token=token,
        user=_build_user_out(db, user),
    )


@router.get("/accounts", response_model=list[PublicAccountOut])
def list_public_accounts(db: Session = Depends(get_db)) -> list[PublicAccountOut]:
    users = db.scalars(
        select(User)
        .where(
            User.is_active.is_(True),
            User.role.in_(["master_admin", "admin_sekolah", "mentor", "wali_siswa"]),
        )
        .order_by(User.full_name.asc())
    ).all()
    institutions_by_id = {
        inst.id: inst for inst in db.scalars(select(Institution)).all()
    }
    groups = db.scalars(
        select(MentoringGroup)
        .where(MentoringGroup.mentor_id.is_not(None))
        .order_by(MentoringGroup.grade_level.asc(), MentoringGroup.name.asc())
    ).all()
    guardian_students = db.scalars(
        select(Student)
        .where(Student.guardian_user_id.is_not(None), Student.is_active.is_(True))
        .order_by(Student.full_name.asc())
    ).all()

    grades_by_mentor: dict = {}
    for group in groups:
        if group.mentor_id is not None:
            grade = (group.grade_level or group.name).strip()
            existing = grades_by_mentor.setdefault(group.mentor_id, [])
            if grade and grade not in existing:
                existing.append(grade)

    students_by_guardian: dict = {}
    for st in guardian_students:
        if st.guardian_user_id is not None:
            students_by_guardian.setdefault(st.guardian_user_id, []).append(st.full_name)

    masters: list[PublicAccountOut] = []
    admins: list[PublicAccountOut] = []
    mentors: list[PublicAccountOut] = []
    guardians: list[PublicAccountOut] = []
    for account in users:
        if account.role == "master_admin":
            masters.append(
                PublicAccountOut(
                    full_name=account.full_name,
                    email=account.email,
                    role=account.role,
                    group_label="Master Admin",
                    institution_id=None,
                    institution_name="Pusat (Master Admin)",
                    institution_type="pusat",
                )
            )
            continue

        inst = institutions_by_id.get(account.institution_id) if account.institution_id else None
        if inst is None or not inst.is_active:
            continue

        if account.role == "admin_sekolah":
            admins.append(
                PublicAccountOut(
                    full_name=account.full_name,
                    email=account.email,
                    role=account.role,
                    group_label="Admin Kampus" if inst.type == "kampus" else "Admin Sekolah",
                    institution_id=inst.id,
                    institution_name=inst.name,
                    institution_type=inst.type,
                )
            )
        elif account.role == "mentor":
            grades = grades_by_mentor.get(account.id, [])
            group_label = f"Mentor • {', '.join(grades)}" if grades else "Mentor"
            mentors.append(
                PublicAccountOut(
                    full_name=account.full_name,
                    email=account.email,
                    role=account.role,
                    group_label=group_label,
                    institution_id=inst.id,
                    institution_name=inst.name,
                    institution_type=inst.type,
                )
            )
        else:
            linked_names = students_by_guardian.get(account.id, [])
            group_label = (
                f"Siswa/Wali • {', '.join(linked_names[:2])}"
                if linked_names
                else "Siswa / Wali"
            )
            guardians.append(
                PublicAccountOut(
                    full_name=account.full_name,
                    email=account.email,
                    role=account.role,
                    group_label=group_label,
                    institution_id=inst.id,
                    institution_name=inst.name,
                    institution_type=inst.type,
                )
            )

    return [*masters, *admins, *mentors, *guardians]


@router.get("/me", response_model=UserOut)
def me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    return _build_user_out(db, current_user)
