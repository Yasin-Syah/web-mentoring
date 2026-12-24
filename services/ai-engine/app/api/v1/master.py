from datetime import date, timedelta
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import hash_password, require_roles
from app.models.orm import AcademicWeek, Institution, MentoringGroup, Student, User
from app.schemas.master import (
    InstitutionCreate,
    InstitutionSummaryOut,
    InstitutionUpdate,
    MasterAdminUserCreate,
    MasterAdminUserOut,
    MasterAdminUserUpdate,
    MasterOverviewOut,
)

router = APIRouter(prefix="/master", tags=["Master Admin"])

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_code(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", raw.strip()).strip("-").upper()
    if len(cleaned) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Kode instansi minimal 2 karakter huruf/angka",
        )
    return cleaned[:30]


def _normalize_email(raw: str) -> str:
    cleaned = raw.strip().lower()
    if not EMAIL_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Format email tidak valid",
        )
    return cleaned


def _build_institution_summary(db: Session, inst: Institution) -> InstitutionSummaryOut:
    admin_count = db.scalar(
        select(func.count(User.id)).where(
            User.institution_id == inst.id,
            User.role == "admin_sekolah",
            User.is_active.is_(True),
        )
    ) or 0
    mentor_count = db.scalar(
        select(func.count(User.id)).where(
            User.institution_id == inst.id,
            User.role == "mentor",
            User.is_active.is_(True),
        )
    ) or 0
    group_count = db.scalar(
        select(func.count(MentoringGroup.id)).where(MentoringGroup.institution_id == inst.id)
    ) or 0
    student_count = db.scalar(
        select(func.count(Student.id)).where(
            Student.institution_id == inst.id,
            Student.is_active.is_(True),
        )
    ) or 0
    return InstitutionSummaryOut(
        id=inst.id,
        code=inst.code,
        name=inst.name,
        type=inst.type,
        city=inst.city,
        yaumiyah_mode=inst.yaumiyah_mode or "paper",
        is_active=bool(inst.is_active),
        created_at=inst.created_at,
        admin_count=int(admin_count),
        mentor_count=int(mentor_count),
        group_count=int(group_count),
        student_count=int(student_count),
    )


def _list_institution_summaries(db: Session) -> list[InstitutionSummaryOut]:
    institutions = db.scalars(
        select(Institution).order_by(Institution.is_active.desc(), Institution.created_at.asc())
    ).all()
    if not institutions:
        return []

    admin_counts = dict(
        db.execute(
            select(User.institution_id, func.count(User.id))
            .where(User.role == "admin_sekolah", User.is_active.is_(True))
            .group_by(User.institution_id)
        ).all()
    )
    mentor_counts = dict(
        db.execute(
            select(User.institution_id, func.count(User.id))
            .where(User.role == "mentor", User.is_active.is_(True))
            .group_by(User.institution_id)
        ).all()
    )
    group_counts = dict(
        db.execute(
            select(MentoringGroup.institution_id, func.count(MentoringGroup.id))
            .group_by(MentoringGroup.institution_id)
        ).all()
    )
    student_counts = dict(
        db.execute(
            select(Student.institution_id, func.count(Student.id))
            .where(Student.is_active.is_(True))
            .group_by(Student.institution_id)
        ).all()
    )

    return [
        InstitutionSummaryOut(
            id=inst.id,
            code=inst.code,
            name=inst.name,
            type=inst.type,
            city=inst.city,
            yaumiyah_mode=inst.yaumiyah_mode or "paper",
            is_active=bool(inst.is_active),
            created_at=inst.created_at,
            admin_count=int(admin_counts.get(inst.id, 0)),
            mentor_count=int(mentor_counts.get(inst.id, 0)),
            group_count=int(group_counts.get(inst.id, 0)),
            student_count=int(student_counts.get(inst.id, 0)),
        )
        for inst in institutions
    ]


@router.get("/overview", response_model=MasterOverviewOut)
def get_master_overview(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("master_admin")),
) -> MasterOverviewOut:
    summaries = _list_institution_summaries(db)
    active_list = [s for s in summaries if s.is_active]
    total_campuses = sum(1 for s in active_list if s.type == "kampus")
    total_schools = len(active_list) - total_campuses

    return MasterOverviewOut(
        total_institutions=len(summaries),
        active_institutions=len(active_list),
        total_schools=total_schools,
        total_campuses=total_campuses,
        total_admins=sum(s.admin_count for s in active_list),
        total_mentors=sum(s.mentor_count for s in active_list),
        total_groups=sum(s.group_count for s in active_list),
        total_students=sum(s.student_count for s in active_list),
        institutions=summaries,
    )


@router.get("/institutions", response_model=list[InstitutionSummaryOut])
def list_institutions(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("master_admin")),
) -> list[InstitutionSummaryOut]:
    return _list_institution_summaries(db)


@router.post("/institutions", response_model=InstitutionSummaryOut, status_code=status.HTTP_201_CREATED)
def create_institution(
    payload: InstitutionCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("master_admin")),
) -> InstitutionSummaryOut:
    code = _normalize_code(payload.code)
    existing = db.scalar(select(Institution).where(func.upper(Institution.code) == code))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kode instansi tersebut sudah terdaftar",
        )

    inst = Institution(
        code=code,
        name=payload.name.strip(),
        type=payload.type,
        city=payload.city.strip() if payload.city and payload.city.strip() else None,
        yaumiyah_mode=payload.yaumiyah_mode,
        is_active=True,
    )
    db.add(inst)
    db.flush()

    # Seed 4 default academic weeks so the new school/campus is ready immediately
    base_monday = date(2026, 7, 20)
    for idx in range(4):
        start_d = base_monday + timedelta(days=idx * 7)
        end_d = start_d + timedelta(days=6)
        db.add(
            AcademicWeek(
                institution_id=inst.id,
                academic_year=payload.academic_year.strip(),
                week_number=idx + 1,
                start_date=start_d,
                end_date=end_d,
            )
        )

    db.commit()
    db.refresh(inst)
    return _build_institution_summary(db, inst)


@router.patch("/institutions/{institution_id}", response_model=InstitutionSummaryOut)
def update_institution(
    institution_id: uuid.UUID,
    payload: InstitutionUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("master_admin")),
) -> InstitutionSummaryOut:
    inst = db.scalar(select(Institution).where(Institution.id == institution_id))
    if inst is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sekolah atau kampus tidak ditemukan",
        )

    if payload.code is not None:
        code = _normalize_code(payload.code)
        duplicate = db.scalar(
            select(Institution).where(
                func.upper(Institution.code) == code,
                Institution.id != institution_id,
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Kode instansi tersebut sudah terdaftar",
            )
        inst.code = code

    if payload.name is not None:
        inst.name = payload.name.strip()
    if payload.type is not None:
        inst.type = payload.type
    if payload.city is not None:
        inst.city = payload.city.strip() or None
    if payload.yaumiyah_mode is not None:
        inst.yaumiyah_mode = payload.yaumiyah_mode
    if payload.is_active is not None:
        inst.is_active = payload.is_active

    db.commit()
    db.refresh(inst)
    return _build_institution_summary(db, inst)


def _build_master_admin_user_out(user: User, inst: Institution | None) -> MasterAdminUserOut:
    return MasterAdminUserOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=bool(user.is_active),
        created_at=user.created_at,
        institution_id=user.institution_id,
        institution_name=inst.name if inst else None,
        institution_code=inst.code if inst else None,
        institution_type=inst.type if inst else None,
    )


@router.get("/admins", response_model=list[MasterAdminUserOut])
def list_institution_admins(
    institution_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("master_admin")),
) -> list[MasterAdminUserOut]:
    stmt = (
        select(User, Institution)
        .outerjoin(Institution, User.institution_id == Institution.id)
        .where(User.role == "admin_sekolah")
        .order_by(User.is_active.desc(), Institution.name.asc().nullslast(), User.full_name.asc())
    )
    if institution_id is not None:
        stmt = stmt.where(User.institution_id == institution_id)
    rows = db.execute(stmt).all()
    return [_build_master_admin_user_out(user, inst) for user, inst in rows]


@router.post("/admins", response_model=MasterAdminUserOut, status_code=status.HTTP_201_CREATED)
def create_institution_admin(
    payload: MasterAdminUserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("master_admin")),
) -> MasterAdminUserOut:
    inst = db.scalar(select(Institution).where(Institution.id == payload.institution_id))
    if inst is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sekolah atau kampus tidak ditemukan",
        )

    email = _normalize_email(payload.email)
    existing = db.scalar(select(User).where(func.lower(User.email) == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email sudah digunakan oleh akun lain",
        )

    admin_user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role="admin_sekolah",
        institution_id=inst.id,
        is_active=True,
    )
    db.add(admin_user)
    db.commit()
    db.refresh(admin_user)
    return _build_master_admin_user_out(admin_user, inst)


@router.patch("/admins/{admin_id}", response_model=MasterAdminUserOut)
def update_institution_admin(
    admin_id: uuid.UUID,
    payload: MasterAdminUserUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("master_admin")),
) -> MasterAdminUserOut:
    admin_user = db.scalar(select(User).where(User.id == admin_id, User.role == "admin_sekolah"))
    if admin_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Akun admin instansi tidak ditemukan",
        )

    if payload.institution_id is not None:
        inst = db.scalar(select(Institution).where(Institution.id == payload.institution_id))
        if inst is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sekolah atau kampus tidak ditemukan",
            )
        admin_user.institution_id = inst.id

    if payload.full_name is not None:
        admin_user.full_name = payload.full_name.strip()

    if payload.email is not None:
        email = _normalize_email(payload.email)
        duplicate = db.scalar(
            select(User).where(func.lower(User.email) == email, User.id != admin_id)
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email sudah digunakan oleh akun lain",
            )
        admin_user.email = email

    if payload.password is not None and payload.password.strip():
        admin_user.password_hash = hash_password(payload.password)

    if payload.is_active is not None:
        admin_user.is_active = payload.is_active

    db.commit()
    db.refresh(admin_user)
    inst = (
        db.scalar(select(Institution).where(Institution.id == admin_user.institution_id))
        if admin_user.institution_id
        else None
    )
    return _build_master_admin_user_out(admin_user, inst)
