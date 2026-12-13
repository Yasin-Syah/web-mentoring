import re
import uuid
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_password, require_roles, resolve_institution_id
from app.models.orm import (
    AcademicWeek,
    MentoringGroup,
    MentoringSession,
    Student,
    User,
    WeeklyMaterial,
)
from app.schemas.mentoring import (
    AdminStudentOut,
    AttendanceRecordOut,
    GroupCreate,
    GroupOut,
    GroupUpdate,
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


def _build_student_out(student: Student, group: MentoringGroup | None) -> AdminStudentOut:
    return AdminStudentOut(
        id=student.id,
        nis=student.nis,
        full_name=student.full_name,
        aliases=list(student.aliases or []),
        group_id=student.group_id,
        group_name=group.name if group else None,
        grade_level=group.grade_level if group else None,
        is_active=bool(student.is_active),
    )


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
        select(Student, MentoringGroup)
        .outerjoin(MentoringGroup, Student.group_id == MentoringGroup.id)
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
    return [_build_student_out(student, group) for student, group in rows]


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
    db.commit()
    db.refresh(student)
    return _build_student_out(student, group)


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

    db.commit()
    db.refresh(student)
    group = (
        db.scalar(select(MentoringGroup).where(MentoringGroup.id == student.group_id))
        if student.group_id
        else None
    )
    return _build_student_out(student, group)
