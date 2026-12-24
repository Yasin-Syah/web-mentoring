from datetime import date, datetime, timedelta, timezone
import re
import uuid
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_password, require_roles, resolve_institution_id
from app.models.orm import (
    AcademicWeek,
    Institution,
    MentoringGroup,
    MentoringSession,
    Student,
    StudentWeeklyProgress,
    User,
    WeeklyMaterial,
    YaumiyahDetail,
    YaumiyahItem,
    YaumiyahSubmission,
)
from app.pipelines.bi_etl import sync_dw
from app.schemas.mentoring import (
    AdminStudentOut,
    AttendanceRecordOut,
    GroupCreate,
    GroupOut,
    GroupUpdate,
    InstitutionSettingsOut,
    InstitutionSettingsUpdate,
    MaterialCreate,
    MaterialOut,
    MentorCreate,
    MentorOut,
    MentorUpdate,
    StudentCreate,
    StudentOut,
    StudentUpdate,
    WeekCreate,
    WeekOut,
)

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/settings", response_model=InstitutionSettingsOut)
def get_institution_settings(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> InstitutionSettingsOut:
    inst = db.scalar(select(Institution).where(Institution.id == inst_id))
    if inst is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instansi tidak ditemukan")
    return InstitutionSettingsOut(
        institution_id=inst.id,
        code=inst.code,
        name=inst.name,
        type=inst.type,
        city=inst.city,
        yaumiyah_mode=inst.yaumiyah_mode or "paper",
    )


@router.patch("/settings", response_model=InstitutionSettingsOut)
def update_institution_settings(
    payload: InstitutionSettingsUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> InstitutionSettingsOut:
    inst = db.scalar(select(Institution).where(Institution.id == inst_id))
    if inst is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instansi tidak ditemukan")
    inst.yaumiyah_mode = payload.yaumiyah_mode
    db.commit()
    db.refresh(inst)
    return InstitutionSettingsOut(
        institution_id=inst.id,
        code=inst.code,
        name=inst.name,
        type=inst.type,
        city=inst.city,
        yaumiyah_mode=inst.yaumiyah_mode or "paper",
    )


@router.get("/weeks", response_model=list[WeekOut])
def list_weeks(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "mentor", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> list[WeekOut]:
    weeks = db.scalars(
        select(AcademicWeek)
        .where(AcademicWeek.institution_id == inst_id)
        .order_by(AcademicWeek.academic_year.desc(), AcademicWeek.week_number.asc())
    ).all()
    return [WeekOut.model_validate(w) for w in weeks]


@router.post("/weeks", response_model=WeekOut, status_code=status.HTTP_201_CREATED)
def create_week(
    payload: WeekCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> WeekOut:
    if payload.end_date < payload.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Tanggal selesai pekan tidak boleh sebelum tanggal mulai",
        )
    academic_year = payload.academic_year.strip()
    existing = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.institution_id == inst_id,
            AcademicWeek.academic_year == academic_year,
            AcademicWeek.week_number == payload.week_number,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Pekan {payload.week_number} pada tahun ajaran {academic_year} sudah ada",
        )

    week = AcademicWeek(
        institution_id=inst_id,
        academic_year=academic_year,
        week_number=payload.week_number,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    db.add(week)
    db.commit()
    db.refresh(week)
    return WeekOut.model_validate(week)


@router.get("/materials", response_model=list[MaterialOut])
def list_materials(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> list[MaterialOut]:
    rows = db.execute(
        select(WeeklyMaterial, AcademicWeek.week_number)
        .join(AcademicWeek, WeeklyMaterial.week_id == AcademicWeek.id)
        .where(WeeklyMaterial.institution_id == inst_id)
        .order_by(AcademicWeek.week_number.asc(), WeeklyMaterial.grade_level.asc())
    ).all()
    return [
        MaterialOut(
            id=mat.id,
            week_id=mat.week_id,
            week_number=week_num,
            grade_level=mat.grade_level,
            title=mat.title,
            key_objectives=mat.key_objectives,
            file_url=mat.file_url,
            created_at=mat.created_at,
        )
        for mat, week_num in rows
    ]


@router.post("/materials", response_model=MaterialOut, status_code=status.HTTP_201_CREATED)
def create_material(
    payload: MaterialCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> MaterialOut:
    week = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.id == payload.week_id,
            AcademicWeek.institution_id == inst_id,
        )
    )
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    material = WeeklyMaterial(
        institution_id=inst_id,
        week_id=payload.week_id,
        grade_level=payload.grade_level.strip(),
        title=payload.title.strip(),
        key_objectives=payload.key_objectives.strip(),
        file_url=payload.file_url,
        uploaded_by=current_user.id,
    )
    db.add(material)
    db.commit()
    db.refresh(material)

    return MaterialOut(
        id=material.id,
        week_id=material.week_id,
        week_number=week.week_number,
        grade_level=material.grade_level,
        title=material.title,
        key_objectives=material.key_objectives,
        file_url=material.file_url,
        created_at=material.created_at,
    )


@router.post("/materials/upload", response_model=MaterialOut, status_code=status.HTTP_201_CREATED)
async def upload_material_with_pdf(
    week_id: uuid.UUID = Form(...),
    grade_level: str = Form(..., min_length=2, max_length=20),
    title: str = Form(..., min_length=3, max_length=200),
    key_objectives: str = Form(..., min_length=5),
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> MaterialOut:
    week = db.scalar(
        select(AcademicWeek).where(
            AcademicWeek.id == week_id,
            AcademicWeek.institution_id == inst_id,
        )
    )
    if week is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pekan akademik tidak ditemukan")

    saved_file_url: str | None = None
    if file is not None and file.filename:
        orig_name = file.filename.strip()
        if not orig_name.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Lampiran materi harus berformat PDF (.pdf).",
            )
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Berkas PDF kosong.",
            )
        if len(raw_bytes) > 15 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ukuran berkas PDF maksimal 15 MB.",
            )
        if not raw_bytes.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Berkas yang diunggah bukan dokumen PDF yang valid.",
            )

        settings = get_settings()
        materials_dir = settings.storage_path / "materials"
        materials_dir.mkdir(parents=True, exist_ok=True)
        grade_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", grade_level.strip()).lower() or "umum"
        filename = f"materi_p{week.week_number}_{grade_slug}_{uuid4().hex[:8]}.pdf"
        (materials_dir / filename).write_bytes(raw_bytes)
        saved_file_url = f"/storage/materials/{filename}"

    material = WeeklyMaterial(
        institution_id=inst_id,
        week_id=week_id,
        grade_level=grade_level.strip(),
        title=title.strip(),
        key_objectives=key_objectives.strip(),
        file_url=saved_file_url,
        uploaded_by=current_user.id,
    )
    db.add(material)
    db.commit()
    db.refresh(material)

    return MaterialOut(
        id=material.id,
        week_id=material.week_id,
        week_number=week.week_number,
        grade_level=material.grade_level,
        title=material.title,
        key_objectives=material.key_objectives,
        file_url=material.file_url,
        created_at=material.created_at,
    )


@router.get("/attendance", response_model=list[AttendanceRecordOut])
def list_mentor_attendance(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> list[AttendanceRecordOut]:
    rows = db.execute(
        select(MentoringSession, MentoringGroup, AcademicWeek, User)
        .join(MentoringGroup, MentoringSession.group_id == MentoringGroup.id)
        .join(AcademicWeek, MentoringSession.week_id == AcademicWeek.id)
        .join(User, MentoringSession.mentor_id == User.id)
        .where(MentoringGroup.institution_id == inst_id)
        .order_by(AcademicWeek.week_number.desc(), MentoringSession.session_date.desc())
    ).all()

    return [
        AttendanceRecordOut(
            session_id=session.id,
            week_id=week.id,
            week_number=week.week_number,
            group_id=group.id,
            group_name=group.name,
            grade_level=group.grade_level,
            mentor_id=mentor.id,
            mentor_name=mentor.full_name,
            session_date=session.session_date,
            location_note=session.location_note,
            mentor_present=session.mentor_present,
            report_status=session.report_status,
        )
        for session, group, week, mentor in rows
    ]


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(raw: str) -> str:
    cleaned = raw.strip().lower()
    if not EMAIL_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Format email tidak valid",
        )
    return cleaned


def _clean_aliases(raw_aliases: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw_aliases:
        trimmed = item.strip()
        if not trimmed:
            continue
        key = trimmed.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(trimmed)
    return cleaned


def _build_group_out(db: Session, group: MentoringGroup) -> GroupOut:
    mentor = db.scalar(select(User).where(User.id == group.mentor_id)) if group.mentor_id else None
    students = db.scalars(
        select(Student)
        .where(Student.group_id == group.id, Student.is_active.is_(True))
        .order_by(Student.nis.asc())
    ).all()
    return GroupOut(
        id=group.id,
        name=group.name,
        grade_level=group.grade_level,
        academic_year=group.academic_year,
        mentor_id=group.mentor_id,
        mentor_name=mentor.full_name if mentor else None,
        students=[
            StudentOut(
                id=s.id,
                nis=s.nis,
                full_name=s.full_name,
                aliases=list(s.aliases or []),
                group_id=s.group_id,
            )
            for s in students
        ],
    )


def _build_student_out(
    student: Student,
    group: MentoringGroup | None,
    guardian: User | None = None,
) -> AdminStudentOut:
    return AdminStudentOut(
        id=student.id,
        nis=student.nis,
        full_name=student.full_name,
        aliases=list(student.aliases or []),
        group_id=student.group_id,
        group_name=group.name if group else None,
        grade_level=group.grade_level if group else None,
        is_active=bool(student.is_active),
        guardian_user_id=guardian.id if guardian else student.guardian_user_id,
        guardian_email=guardian.email if guardian else None,
        guardian_full_name=guardian.full_name if guardian else None,
    )


def _sync_student_guardian_account(
    db: Session,
    student: Student,
    inst_id: uuid.UUID,
    raw_email: str | None,
    raw_password: str | None,
) -> User | None:
    email_provided = raw_email is not None and raw_email.strip() != ""
    pw_provided = raw_password is not None and raw_password.strip() != ""

    if not email_provided and not pw_provided:
        if student.guardian_user_id is None:
            return None
        return db.scalar(select(User).where(User.id == student.guardian_user_id))

    existing_guardian = (
        db.scalar(select(User).where(User.id == student.guardian_user_id))
        if student.guardian_user_id is not None
        else None
    )

    if existing_guardian is None:
        if not email_provided:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Email akun siswa/wali wajib diisi saat membuat akun login",
            )
        if not pw_provided or len(raw_password.strip()) < 6:  # type: ignore[union-attr]
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Kata sandi akun siswa/wali minimal 6 karakter",
            )
        email = _normalize_email(raw_email)  # type: ignore[arg-type]
        dup = db.scalar(select(User).where(func.lower(User.email) == email))
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email tersebut sudah digunakan oleh akun lain",
            )
        guardian = User(
            full_name=f"Akun {student.full_name}"[:120],
            email=email,
            password_hash=hash_password(raw_password.strip()),  # type: ignore[union-attr]
            role="wali_siswa",
            institution_id=inst_id,
            is_active=True,
        )
        db.add(guardian)
        db.flush()
        student.guardian_user_id = guardian.id
        return guardian

    if email_provided:
        email = _normalize_email(raw_email)  # type: ignore[arg-type]
        dup = db.scalar(
            select(User).where(func.lower(User.email) == email, User.id != existing_guardian.id)
        )
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email tersebut sudah digunakan oleh akun lain",
            )
        existing_guardian.email = email
    if pw_provided:
        if len(raw_password.strip()) < 6:  # type: ignore[union-attr]
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Kata sandi akun siswa/wali minimal 6 karakter",
            )
        existing_guardian.password_hash = hash_password(raw_password.strip())  # type: ignore[union-attr]
    return existing_guardian


def _build_mentor_out(db: Session, mentor: User) -> MentorOut:
    groups = db.scalars(
        select(MentoringGroup)
        .where(MentoringGroup.mentor_id == mentor.id)
        .order_by(MentoringGroup.grade_level.asc(), MentoringGroup.name.asc())
    ).all()
    group_names = [g.name for g in groups]
    return MentorOut(
        id=mentor.id,
        full_name=mentor.full_name,
        email=mentor.email,
        role=mentor.role,
        is_active=bool(mentor.is_active),
        created_at=mentor.created_at,
        group_count=len(group_names),
        group_names=group_names,
    )


@router.get("/mentors", response_model=list[MentorOut])
def list_mentors(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> list[MentorOut]:
    mentors = db.scalars(
        select(User)
        .where(User.role == "mentor", User.institution_id == inst_id)
        .order_by(User.is_active.desc(), User.full_name.asc())
    ).all()
    groups = db.scalars(
        select(MentoringGroup)
        .where(
            MentoringGroup.institution_id == inst_id,
            MentoringGroup.mentor_id.is_not(None),
        )
        .order_by(MentoringGroup.grade_level.asc(), MentoringGroup.name.asc())
    ).all()
    groups_by_mentor: dict[uuid.UUID, list[str]] = {}
    for g in groups:
        if g.mentor_id is not None:
            groups_by_mentor.setdefault(g.mentor_id, []).append(g.name)

    return [
        MentorOut(
            id=m.id,
            full_name=m.full_name,
            email=m.email,
            role=m.role,
            is_active=bool(m.is_active),
            created_at=m.created_at,
            group_count=len(groups_by_mentor.get(m.id, [])),
            group_names=groups_by_mentor.get(m.id, []),
        )
        for m in mentors
    ]


@router.post("/mentors", response_model=MentorOut, status_code=status.HTTP_201_CREATED)
def create_mentor(
    payload: MentorCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> MentorOut:
    email = _normalize_email(payload.email)
    existing = db.scalar(select(User).where(func.lower(User.email) == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email sudah digunakan oleh akun lain",
        )

    mentor = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role="mentor",
        institution_id=inst_id,
        is_active=True,
    )
    db.add(mentor)
    db.commit()
    db.refresh(mentor)
    return _build_mentor_out(db, mentor)


@router.patch("/mentors/{mentor_id}", response_model=MentorOut)
def update_mentor(
    mentor_id: uuid.UUID,
    payload: MentorUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> MentorOut:
    mentor = db.scalar(
        select(User).where(
            User.id == mentor_id,
            User.role == "mentor",
            User.institution_id == inst_id,
        )
    )
    if mentor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentor tidak ditemukan")

    if payload.full_name is not None:
        mentor.full_name = payload.full_name.strip()

    if payload.email is not None:
        email = _normalize_email(payload.email)
        duplicate = db.scalar(
            select(User).where(func.lower(User.email) == email, User.id != mentor_id)
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email sudah digunakan oleh akun lain",
            )
        mentor.email = email

    if payload.password is not None and payload.password.strip():
        mentor.password_hash = hash_password(payload.password)

    if payload.is_active is not None:
        mentor.is_active = payload.is_active

    db.commit()
    db.refresh(mentor)
    return _build_mentor_out(db, mentor)


@router.get("/groups", response_model=list[GroupOut])
def list_groups_with_students(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> list[GroupOut]:
    groups = db.scalars(
        select(MentoringGroup)
        .where(MentoringGroup.institution_id == inst_id)
        .order_by(MentoringGroup.grade_level.asc(), MentoringGroup.name.asc())
    ).all()
    return [_build_group_out(db, group) for group in groups]


@router.post("/groups", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> GroupOut:
    if payload.mentor_id is not None:
        mentor = db.scalar(
            select(User).where(
                User.id == payload.mentor_id,
                User.role == "mentor",
                User.institution_id == inst_id,
            )
        )
        if mentor is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentor tidak ditemukan")

    group = MentoringGroup(
        institution_id=inst_id,
        name=payload.name.strip(),
        grade_level=payload.grade_level.strip(),
        academic_year=payload.academic_year.strip(),
        mentor_id=payload.mentor_id,
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return _build_group_out(db, group)


@router.patch("/groups/{group_id}", response_model=GroupOut)
def update_group(
    group_id: uuid.UUID,
    payload: GroupUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> GroupOut:
    group = db.scalar(
        select(MentoringGroup).where(
            MentoringGroup.id == group_id,
            MentoringGroup.institution_id == inst_id,
        )
    )
    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kelompok tidak ditemukan")

    if payload.name is not None:
        group.name = payload.name.strip()
    if payload.grade_level is not None:
        group.grade_level = payload.grade_level.strip()
    if payload.academic_year is not None:
        group.academic_year = payload.academic_year.strip()

    if payload.clear_mentor:
        group.mentor_id = None
    elif payload.mentor_id is not None:
        mentor = db.scalar(
            select(User).where(
                User.id == payload.mentor_id,
                User.role == "mentor",
                User.institution_id == inst_id,
            )
        )
        if mentor is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentor tidak ditemukan")
        group.mentor_id = payload.mentor_id

    db.commit()
    db.refresh(group)
    return _build_group_out(db, group)


@router.delete("/groups/{group_id}")
def delete_group(
    group_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> dict[str, object]:
    group = db.scalar(
        select(MentoringGroup).where(
            MentoringGroup.id == group_id,
            MentoringGroup.institution_id == inst_id,
        )
    )
    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kelompok tidak ditemukan")

    has_students = db.scalar(select(Student.id).where(Student.group_id == group_id).limit(1))
    has_sessions = db.scalar(
        select(MentoringSession.id).where(MentoringSession.group_id == group_id).limit(1)
    )
    if has_students is not None or has_sessions is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kelompok tidak dapat dihapus karena masih memiliki siswa atau riwayat sesi mentoring. Pindahkan siswa terlebih dahulu.",
        )

    db.delete(group)
    db.commit()
    return {"deleted": True, "id": str(group_id)}


@router.get("/students", response_model=list[AdminStudentOut])
def list_students(
    group_id: uuid.UUID | None = Query(default=None),
    include_inactive: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> list[AdminStudentOut]:
    stmt = (
        select(Student, MentoringGroup, User)
        .outerjoin(MentoringGroup, Student.group_id == MentoringGroup.id)
        .outerjoin(User, Student.guardian_user_id == User.id)
        .where(Student.institution_id == inst_id)
    )
    if group_id is not None:
        stmt = stmt.where(Student.group_id == group_id)
    if not include_inactive:
        stmt = stmt.where(Student.is_active.is_(True))

    stmt = stmt.order_by(
        Student.is_active.desc(),
        MentoringGroup.grade_level.asc().nullslast(),
        Student.full_name.asc(),
    )
    rows = db.execute(stmt).all()
    return [_build_student_out(student, group, guardian) for student, group, guardian in rows]


@router.post("/students", response_model=AdminStudentOut, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> AdminStudentOut:
    nis = payload.nis.strip()
    existing = db.scalar(
        select(Student).where(
            Student.institution_id == inst_id,
            func.lower(Student.nis) == nis.lower(),
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="NIS tersebut sudah terdaftar",
        )

    group: MentoringGroup | None = None
    if payload.group_id is not None:
        group = db.scalar(
            select(MentoringGroup).where(
                MentoringGroup.id == payload.group_id,
                MentoringGroup.institution_id == inst_id,
            )
        )
        if group is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Kelompok tidak ditemukan"
            )

    student = Student(
        institution_id=inst_id,
        nis=nis,
        full_name=payload.full_name.strip(),
        aliases=_clean_aliases(payload.aliases),
        group_id=payload.group_id,
        is_active=payload.is_active,
    )
    db.add(student)
    db.flush()
    guardian = _sync_student_guardian_account(
        db=db,
        student=student,
        inst_id=inst_id,
        raw_email=payload.account_email,
        raw_password=payload.account_password,
    )
    db.commit()
    db.refresh(student)
    return _build_student_out(student, group, guardian)


@router.patch("/students/{student_id}", response_model=AdminStudentOut)
def update_student(
    student_id: uuid.UUID,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> AdminStudentOut:
    student = db.scalar(
        select(Student).where(Student.id == student_id, Student.institution_id == inst_id)
    )
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Siswa tidak ditemukan")

    if payload.nis is not None:
        nis = payload.nis.strip()
        duplicate = db.scalar(
            select(Student).where(
                Student.institution_id == inst_id,
                func.lower(Student.nis) == nis.lower(),
                Student.id != student_id,
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="NIS tersebut sudah terdaftar",
            )
        student.nis = nis

    if payload.full_name is not None:
        student.full_name = payload.full_name.strip()

    if payload.aliases is not None:
        student.aliases = _clean_aliases(payload.aliases)

    if payload.clear_group:
        student.group_id = None
    elif payload.group_id is not None:
        group = db.scalar(
            select(MentoringGroup).where(
                MentoringGroup.id == payload.group_id,
                MentoringGroup.institution_id == inst_id,
            )
        )
        if group is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Kelompok tidak ditemukan"
            )
        student.group_id = payload.group_id

    if payload.is_active is not None:
        student.is_active = payload.is_active

    guardian = _sync_student_guardian_account(
        db=db,
        student=student,
        inst_id=inst_id,
        raw_email=payload.account_email,
        raw_password=payload.account_password,
    )

    db.commit()
    db.refresh(student)
    group = (
        db.scalar(select(MentoringGroup).where(MentoringGroup.id == student.group_id))
        if student.group_id
        else None
    )
    return _build_student_out(student, group, guardian)


_SYNTH_ARCHETYPES: list[dict[str, object]] = [
    {
        "label": "Konsisten Tinggi",
        "yaumiyah_pcts": [86, 89, 91, 90, 93, 94],
        "wajib_pcts": [95, 97, 97, 97, 100, 100],
        "sunnah_pcts": [71, 71, 86, 86, 86, 100],
        "quran_pcts": [79, 86, 86, 86, 93, 93],
        "akhlak_pcts": [86, 86, 93, 93, 93, 93],
        "comp_scores": [5, 5, 5, 5, 5, 5],
        "attendance": ["hadir", "hadir", "hadir", "hadir", "hadir", "hadir"],
        "sentiment": "positif",
        "notes": "Istiqamah dalam ibadah harian dan menjadi teladan bagi teman sekelompok.",
    },
    {
        "label": "Progresif Menanjak",
        "yaumiyah_pcts": [63, 70, 76, 81, 86, 90],
        "wajib_pcts": [77, 83, 86, 91, 94, 97],
        "sunnah_pcts": [29, 43, 57, 71, 71, 86],
        "quran_pcts": [43, 57, 64, 71, 79, 86],
        "akhlak_pcts": [64, 71, 79, 86, 93, 93],
        "comp_scores": [3, 4, 4, 4, 5, 5],
        "attendance": ["hadir", "hadir", "hadir", "hadir", "hadir", "hadir"],
        "sentiment": "positif",
        "notes": "Menunjukkan peningkatan konsisten pada shalat wajib, tilawah, dan keaktifan diskusi.",
    },
    {
        "label": "Teoretis / Perlu Pembiasaan",
        "yaumiyah_pcts": [64, 62, 60, 58, 57, 56],
        "wajib_pcts": [74, 71, 69, 69, 66, 66],
        "sunnah_pcts": [29, 29, 29, 29, 14, 14],
        "quran_pcts": [43, 43, 43, 36, 36, 36],
        "akhlak_pcts": [71, 64, 64, 64, 64, 64],
        "comp_scores": [4, 4, 5, 4, 5, 5],
        "attendance": ["hadir", "hadir", "hadir", "hadir", "hadir", "hadir"],
        "sentiment": "netral",
        "notes": "Sangat paham materi di saung, perlu pengingat rutin agar konsisten mengamalkan di rumah.",
    },
    {
        "label": "Praktisi / Perlu Penguatan Materi",
        "yaumiyah_pcts": [78, 80, 82, 83, 84, 85],
        "wajib_pcts": [89, 91, 91, 94, 94, 94],
        "sunnah_pcts": [57, 57, 71, 71, 71, 71],
        "quran_pcts": [64, 71, 71, 71, 79, 79],
        "akhlak_pcts": [79, 79, 86, 86, 86, 86],
        "comp_scores": [2, 3, 3, 2, 3, 3],
        "attendance": ["hadir", "hadir", "hadir", "hadir", "hadir", "hadir"],
        "sentiment": "netral",
        "notes": "Rajin beribadah harian, namun perlu pendampingan ulang untuk memahami poin inti materi.",
    },
    {
        "label": "Prioritas Pendampingan",
        "yaumiyah_pcts": [82, 76, 68, 58, 49, 41],
        "wajib_pcts": [89, 83, 74, 63, 54, 46],
        "sunnah_pcts": [57, 43, 29, 29, 14, 14],
        "quran_pcts": [71, 64, 57, 43, 36, 29],
        "akhlak_pcts": [79, 71, 64, 57, 50, 43],
        "comp_scores": [4, 4, 3, 3, 2, 2],
        "attendance": ["hadir", "hadir", "hadir", "hadir", "izin", "sakit"],
        "sentiment": "butuh_perhatian",
        "notes": "Terjadi penurunan amalan berturut-turut dalam beberapa pekan. Perlu bincang hangat & koordinasi orang tua.",
    },
]

_SYNTH_MATERIALS: list[tuple[str, str]] = [
    ("Adab Menjaga Shalat Lima Waktu", "Membiasakan shalat di awal waktu dan wudhu yang tertib."),
    ("Birrul Walidain & Kebersihan Saung", "Mempraktikkan bantuan harian kepada orang tua serta menjaga kebersihan."),
    ("Etika Berteman & Menjaga Lisan", "Menunjukkan ucapan yang santun serta saling menghormati teman sebaya."),
    ("Disiplin Tilawah & Murajaah", "Menargetkan tilawah harian dan menjaga hafalan surat pendek."),
    ("Menjaga Amanah & Kejujuran", "Jujur mengisi lembar mutabaah yaumiyah dan bertanggung jawab atas tugas."),
    ("Syukur, Sabar, & Peduli Sesama", "Merefleksikan rasa syukur dan membiasakan sikap tolong-menolong."),
]


@router.post("/seed-synthetic-demo")
def seed_synthetic_demo_data(
    overwrite: bool = Query(default=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin_sekolah", "master_admin")),
    inst_id: uuid.UUID = Depends(resolve_institution_id),
) -> dict[str, object]:
    """Seed 6 weeks of verified synthetic mentoring data across 5 archetypes for BI & DL preview."""
    now = datetime.now(timezone.utc)

    existing_weeks = db.scalars(
        select(AcademicWeek)
        .where(AcademicWeek.institution_id == inst_id)
        .order_by(AcademicWeek.academic_year.desc(), AcademicWeek.week_number.asc())
    ).all()

    academic_year = existing_weeks[0].academic_year if existing_weeks else "2026/2027-Ganjil"
    weeks_by_num = {w.week_number: w for w in existing_weeks if w.academic_year == academic_year}
    last_end = (
        max(w.end_date for w in weeks_by_num.values())
        if weeks_by_num
        else date(2026, 7, 19)
    )
    for wk_num in range(1, 7):
        if wk_num not in weeks_by_num:
            start_d = last_end + timedelta(days=1)
            end_d = start_d + timedelta(days=6)
            last_end = end_d
            wk = AcademicWeek(
                institution_id=inst_id,
                academic_year=academic_year,
                week_number=wk_num,
                start_date=start_d,
                end_date=end_d,
            )
            db.add(wk)
            db.flush()
            weeks_by_num[wk_num] = wk

    target_weeks = [weeks_by_num[n] for n in range(1, 7)]
    week_ids = [w.id for w in target_weeks]

    groups = db.scalars(
        select(MentoringGroup)
        .where(MentoringGroup.institution_id == inst_id)
        .order_by(MentoringGroup.grade_level.asc(), MentoringGroup.name.asc())
    ).all()
    if not groups:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Belum ada kelompok mentoring pada instansi ini.",
        )

    students = db.scalars(
        select(Student)
        .where(
            Student.institution_id == inst_id,
            Student.is_active.is_(True),
            Student.group_id.is_not(None),
        )
        .order_by(Student.group_id.asc(), Student.nis.asc())
    ).all()
    if not students:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Belum ada siswa aktif dalam kelompok pada instansi ini.",
        )

    items = db.scalars(select(YaumiyahItem).order_by(YaumiyahItem.sort_order.asc())).all()
    if not items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Master item yaumiyah belum tersedia.",
        )

    # Ensure weekly materials exist for every group grade level across weeks 1..6
    existing_mat_keys = {
        (m.week_id, m.grade_level)
        for m in db.scalars(
            select(WeeklyMaterial).where(
                WeeklyMaterial.institution_id == inst_id,
                WeeklyMaterial.week_id.in_(week_ids),
            )
        ).all()
    }
    grade_levels = sorted({g.grade_level for g in groups})
    for wk_idx, wk in enumerate(target_weeks):
        mat_title, mat_obj = _SYNTH_MATERIALS[wk_idx % len(_SYNTH_MATERIALS)]
        for grade in grade_levels:
            if (wk.id, grade) not in existing_mat_keys:
                db.add(
                    WeeklyMaterial(
                        institution_id=inst_id,
                        week_id=wk.id,
                        grade_level=grade,
                        title=mat_title,
                        key_objectives=mat_obj,
                        uploaded_by=current_user.id,
                    )
                )

    student_ids = [s.id for s in students]
    group_ids = [g.id for g in groups]

    existing_subs = {
        (sub.student_id, sub.week_id): sub
        for sub in db.scalars(
            select(YaumiyahSubmission).where(
                YaumiyahSubmission.student_id.in_(student_ids),
                YaumiyahSubmission.week_id.in_(week_ids),
            )
        ).all()
    }
    existing_progs = {
        (p.student_id, p.week_id): p
        for p in db.scalars(
            select(StudentWeeklyProgress).where(
                StudentWeeklyProgress.student_id.in_(student_ids),
                StudentWeeklyProgress.week_id.in_(week_ids),
            )
        ).all()
    }
    existing_sessions = {
        (sess.group_id, sess.week_id): sess
        for sess in db.scalars(
            select(MentoringSession).where(
                MentoringSession.group_id.in_(group_ids),
                MentoringSession.week_id.in_(week_ids),
            )
        ).all()
    }

    # Ensure mentoring session exists for each group & week (for mentor attendance KPI)
    for grp in groups:
        for wk in target_weeks:
            sess = existing_sessions.get((grp.id, wk.id))
            if sess is None:
                sess = MentoringSession(
                    group_id=grp.id,
                    week_id=wk.id,
                    mentor_id=grp.mentor_id or current_user.id,
                    session_date=datetime.combine(wk.start_date, datetime.min.time(), tzinfo=timezone.utc)
                    + timedelta(days=4, hours=8),
                    location_note="Saung Mentoring",
                    mentor_present=True,
                    report_status="verified",
                )
                db.add(sess)
                existing_sessions[(grp.id, wk.id)] = sess
            elif overwrite:
                sess.mentor_present = True
                sess.report_status = "verified"

    # Assign archetypes cyclically within each group so every group has balanced quadrants
    students_by_group: dict[uuid.UUID, list[Student]] = {}
    for st in students:
        if st.group_id is not None:
            students_by_group.setdefault(st.group_id, []).append(st)

    subs_to_clear_ids: list[uuid.UUID] = []
    subs_to_populate: list[tuple[YaumiyahSubmission, dict[str, object], int, int]] = []
    students_seeded = 0
    submissions_seeded = 0

    for grp in groups:
        grp_students = students_by_group.get(grp.id, [])
        for st_idx, st in enumerate(grp_students):
            archetype = _SYNTH_ARCHETYPES[st_idx % len(_SYNTH_ARCHETYPES)]
            students_seeded += 1
            for wk_idx, wk in enumerate(target_weeks):
                sub = existing_subs.get((st.id, wk.id))
                if sub is None:
                    sub = YaumiyahSubmission(
                        student_id=st.id,
                        week_id=wk.id,
                        uploaded_by=current_user.id,
                        image_url=f"/storage/omr/synth_{st.nis}_w{wk.week_number}.jpg",
                        status="verified",
                        verified_at=now,
                    )
                    db.add(sub)
                    subs_to_populate.append((sub, archetype, st_idx, wk_idx))
                    submissions_seeded += 1
                elif overwrite:
                    sub.status = "verified"
                    sub.verified_at = now
                    subs_to_clear_ids.append(sub.id)
                    subs_to_populate.append((sub, archetype, st_idx, wk_idx))
                    submissions_seeded += 1

                prog = existing_progs.get((st.id, wk.id))
                att_val = str(archetype["attendance"][wk_idx])  # type: ignore[index]
                comp_raw = int(archetype["comp_scores"][wk_idx])  # type: ignore[index]
                comp_val = None if att_val in {"izin", "sakit", "alpa"} else comp_raw
                sent_val = str(archetype["sentiment"])
                note_val = str(archetype["notes"])
                sess = existing_sessions[(grp.id, wk.id)]

                if prog is None:
                    db.add(
                        StudentWeeklyProgress(
                            session_id=sess.id,
                            student_id=st.id,
                            week_id=wk.id,
                            attendance=att_val,
                            comprehension_score=comp_val,
                            attitude_notes=note_val,
                            sentiment=sent_val,
                            ambiguous_entity=False,
                            status="verified",
                            verified_at=now,
                        )
                    )
                elif overwrite:
                    prog.session_id = sess.id
                    prog.attendance = att_val
                    prog.comprehension_score = comp_val
                    prog.attitude_notes = note_val
                    prog.sentiment = sent_val
                    prog.ambiguous_entity = False
                    prog.status = "verified"
                    prog.verified_at = now

    db.flush()

    if subs_to_clear_ids:
        db.execute(delete(YaumiyahDetail).where(YaumiyahDetail.submission_id.in_(subs_to_clear_ids)))

    detail_rows: list[YaumiyahDetail] = []
    for sub, archetype, st_idx, wk_idx in subs_to_populate:
        cat_pcts = {
            "wajib": float(archetype["wajib_pcts"][wk_idx]),  # type: ignore[index]
            "sunnah": float(archetype["sunnah_pcts"][wk_idx]),  # type: ignore[index]
            "quran": float(archetype["quran_pcts"][wk_idx]),  # type: ignore[index]
            "akhlak": float(archetype["akhlak_pcts"][wk_idx]),  # type: ignore[index]
        }
        cat_items: dict[str, list[YaumiyahItem]] = {}
        for item in items:
            cat_items.setdefault(item.category, []).append(item)

        for cat_key, c_items in cat_items.items():
            total_cells = len(c_items) * 7
            pct = cat_pcts.get(cat_key, float(archetype["yaumiyah_pcts"][wk_idx]))  # type: ignore[index]
            target_done = int(round((pct / 100.0) * total_cells))
            # Distribute done cells smoothly across days/items using coprime stride
            cell_idx = 0
            offset = (st_idx * 3 + wk_idx * 2) % max(total_cells, 1)
            for item in c_items:
                for day in range(1, 8):
                    pos = (cell_idx + offset) % total_cells
                    cell_status = "done" if pos < target_done else "missed"
                    detail_rows.append(
                        YaumiyahDetail(
                            submission_id=sub.id,
                            item_id=item.id,
                            day_of_week=day,
                            ai_status=cell_status,
                            ai_confidence=0.96,
                            final_status=cell_status,
                        )
                    )
                    cell_idx += 1

    db.add_all(detail_rows)
    db.commit()

    dw_counts = sync_dw(db)
    return {
        "status": "ok",
        "institution_id": str(inst_id),
        "academic_year": academic_year,
        "weeks_count": len(target_weeks),
        "students_seeded": students_seeded,
        "submissions_seeded": submissions_seeded,
        "details_seeded": len(detail_rows),
        "dw_synced": dw_counts,
    }
