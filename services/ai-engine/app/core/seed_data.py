from datetime import date, datetime, timezone
import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import load_omr_layout
from app.core.database import SessionLocal, engine
from app.core.security import hash_password
import app.models.dw_orm  # noqa: F401
from app.models.orm import (
    AcademicWeek,
    Base,
    Institution,
    MentoringGroup,
    MentoringSession,
    Student,
    User,
    WeeklyMaterial,
    YaumiyahItem,
)

DEFAULT_INSTITUTION_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
MASTER_ADMIN_ID = uuid.UUID("11111111-1111-4111-8111-111111111100")
ADMIN_ID = uuid.UUID("11111111-1111-4111-8111-111111111101")
MENTOR_SALMAN_ID = uuid.UUID("11111111-1111-4111-8111-111111111102")
MENTOR_AISYAH_ID = uuid.UUID("11111111-1111-4111-8111-111111111103")
WALI_FARHAN_ID = uuid.UUID("11111111-1111-4111-8111-111111111104")

GROUP_SD5_ID = uuid.UUID("22222222-2222-4222-8222-222222222201")
GROUP_SMP7_ID = uuid.UUID("22222222-2222-4222-8222-222222222202")

WEEK_IDS = [
    uuid.UUID("44444444-4444-4444-8444-444444444401"),
    uuid.UUID("44444444-4444-4444-8444-444444444402"),
    uuid.UUID("44444444-4444-4444-8444-444444444403"),
    uuid.UUID("44444444-4444-4444-8444-444444444404"),
]


def seed_initial_data(db: Session) -> None:
    """Idempotently seed Sekolah Alam Purwakarta baseline data."""
    if db.scalar(select(User.id).limit(1)) is not None:
        return

    pw_hash = hash_password("password123")

    default_institution = Institution(
        id=DEFAULT_INSTITUTION_ID,
        code="SAP-PWK",
        name="Sekolah Alam Purwakarta",
        type="sekolah_terpadu",
        city="Purwakarta",
        is_active=True,
    )
    db.add(default_institution)
    db.flush()

    users = [
        User(
            id=MASTER_ADMIN_ID,
            full_name="Master Admin Pusat",
            email="master@mentoring.id",
            password_hash=pw_hash,
            role="master_admin",
            institution_id=None,
        ),
        User(
            id=ADMIN_ID,
            full_name="Ustadz Ahmad Fauzi",
            email="admin@sekolahalampurwakarta.sch.id",
            password_hash=pw_hash,
            role="admin_sekolah",
            institution_id=DEFAULT_INSTITUTION_ID,
        ),
        User(
            id=MENTOR_SALMAN_ID,
            full_name="Ustadz Salman Al-Farisi",
            email="salman@sekolahalampurwakarta.sch.id",
            password_hash=pw_hash,
            role="mentor",
            institution_id=DEFAULT_INSTITUTION_ID,
        ),
        User(
            id=MENTOR_AISYAH_ID,
            full_name="Ustadzah Aisyah Rahmawati",
            email="aisyah@sekolahalampurwakarta.sch.id",
            password_hash=pw_hash,
            role="mentor",
            institution_id=DEFAULT_INSTITUTION_ID,
        ),
        User(
            id=WALI_FARHAN_ID,
            full_name="Wali Muhammad Farhan",
            email="farhan@sekolahalampurwakarta.sch.id",
            password_hash=pw_hash,
            role="wali_siswa",
            institution_id=DEFAULT_INSTITUTION_ID,
        ),
    ]
    db.add_all(users)
    db.flush()

    groups = [
        MentoringGroup(
            id=GROUP_SD5_ID,
            institution_id=DEFAULT_INSTITUTION_ID,
            name="Kelompok Saung Pinus - Kelas 5 SD",
            grade_level="SD-5",
            mentor_id=MENTOR_SALMAN_ID,
            academic_year="2026/2027-Ganjil",
        ),
        MentoringGroup(
            id=GROUP_SMP7_ID,
            institution_id=DEFAULT_INSTITUTION_ID,
            name="Kelompok Saung Bambu - Kelas 7 SMP",
            grade_level="SMP-7",
            mentor_id=MENTOR_AISYAH_ID,
            academic_year="2026/2027-Ganjil",
        ),
    ]
    db.add_all(groups)
    db.flush()

    students = [
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333301"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-501",
            full_name="Muhammad Farhan Pratama",
            aliases=["Farhan", "Aan"],
            group_id=GROUP_SD5_ID,
            guardian_user_id=WALI_FARHAN_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333302"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-502",
            full_name="Zayd Abdurrahman",
            aliases=["Zayd", "Zaid"],
            group_id=GROUP_SD5_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333303"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-503",
            full_name="Rayyan Al-Fatih",
            aliases=["Rayyan", "Yan"],
            group_id=GROUP_SD5_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333304"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-504",
            full_name="Bintang Ramadhan",
            aliases=["Bintang", "Bin"],
            group_id=GROUP_SD5_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333305"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-505",
            full_name="Daffa Hakim Nugroho",
            aliases=["Daffa", "Daf"],
            group_id=GROUP_SD5_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333306"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-701",
            full_name="Aisyah Zahra Salsabila",
            aliases=["Zahra", "Ara"],
            group_id=GROUP_SMP7_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333307"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-702",
            full_name="Nayla Putri Azzahra",
            aliases=["Nayla", "Nay"],
            group_id=GROUP_SMP7_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333308"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-703",
            full_name="Khadijah Salma Fitria",
            aliases=["Salma", "Ima"],
            group_id=GROUP_SMP7_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333309"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-704",
            full_name="Hana Humaira",
            aliases=["Hana", "Humaira"],
            group_id=GROUP_SMP7_ID,
        ),
        Student(
            id=uuid.UUID("33333333-3333-4333-8333-333333333310"),
            institution_id=DEFAULT_INSTITUTION_ID,
            nis="SAP-2026-705",
            full_name="Bilqis Nurul Izzah",
            aliases=["Bilqis", "Iqis"],
            group_id=GROUP_SMP7_ID,
        ),
    ]
    db.add_all(students)

    layout = load_omr_layout()
    items = [
        YaumiyahItem(
            code=item["code"],
            label=item["label"],
            category=item["category"],
            sort_order=idx,
        )
        for idx, item in enumerate(layout["grid"]["items"], start=1)
    ]
    db.add_all(items)

    weeks = [
        AcademicWeek(
            id=WEEK_IDS[0],
            institution_id=DEFAULT_INSTITUTION_ID,
            academic_year="2026/2027-Ganjil",
            week_number=1,
            start_date=date(2026, 7, 20),
            end_date=date(2026, 7, 26),
        ),
        AcademicWeek(
            id=WEEK_IDS[1],
            institution_id=DEFAULT_INSTITUTION_ID,
            academic_year="2026/2027-Ganjil",
            week_number=2,
            start_date=date(2026, 7, 27),
            end_date=date(2026, 8, 2),
        ),
        AcademicWeek(
            id=WEEK_IDS[2],
            institution_id=DEFAULT_INSTITUTION_ID,
            academic_year="2026/2027-Ganjil",
            week_number=3,
            start_date=date(2026, 8, 3),
            end_date=date(2026, 8, 9),
        ),
        AcademicWeek(
            id=WEEK_IDS[3],
            institution_id=DEFAULT_INSTITUTION_ID,
            academic_year="2026/2027-Ganjil",
            week_number=4,
            start_date=date(2026, 8, 10),
            end_date=date(2026, 8, 16),
        ),
    ]
    db.add_all(weeks)
    db.flush()

    materials = [
        WeeklyMaterial(
            id=uuid.UUID("55555555-5555-4555-8555-555555555501"),
            institution_id=DEFAULT_INSTITUTION_ID,
            week_id=WEEK_IDS[0],
            grade_level="SD-5",
            title="Adab Menjaga Shalat Lima Waktu di Awal Waktu",
            key_objectives="Siswa memahami keutamaan shalat di awal waktu, tata cara wudhu tertib, dan berlatih membiasakan shalat Subuh berjamaah.",
            uploaded_by=ADMIN_ID,
        ),
        WeeklyMaterial(
            id=uuid.UUID("55555555-5555-4555-8555-555555555502"),
            institution_id=DEFAULT_INSTITUTION_ID,
            week_id=WEEK_IDS[0],
            grade_level="SMP-7",
            title="Membangun Kesadaran Shalat Khusyuk & Amanah",
            key_objectives="Siswa mampu merefleksikan makna bacaan shalat serta menunjukkan sikap amanah dalam tugas sekolah dan rumah.",
            uploaded_by=ADMIN_ID,
        ),
        WeeklyMaterial(
            id=uuid.UUID("55555555-5555-4555-8555-555555555503"),
            institution_id=DEFAULT_INSTITUTION_ID,
            week_id=WEEK_IDS[1],
            grade_level="SD-5",
            title="Birrul Walidain & Merawat Kebersihan Lingkungan Saung",
            key_objectives="Siswa mempraktikkan minimal satu bantuan harian kepada orang tua dan menjaga kebersihan area belajar alam.",
            uploaded_by=ADMIN_ID,
        ),
        WeeklyMaterial(
            id=uuid.UUID("55555555-5555-4555-8555-555555555504"),
            institution_id=DEFAULT_INSTITUTION_ID,
            week_id=WEEK_IDS[1],
            grade_level="SMP-7",
            title="Etika Pergaulan Islami & Komitmen Tilawah Harian",
            key_objectives="Siswa menjaga lisan yang santun kepada teman sebaya serta menargetkan tilawah minimal satu halaman setiap hari.",
            uploaded_by=ADMIN_ID,
        ),
    ]
    db.add_all(materials)

    sessions = [
        MentoringSession(
            id=uuid.UUID("66666666-6666-4666-8666-666666666601"),
            group_id=GROUP_SD5_ID,
            week_id=WEEK_IDS[0],
            mentor_id=MENTOR_SALMAN_ID,
            session_date=datetime(2026, 7, 24, 15, 30, tzinfo=timezone.utc),
            location_note="Saung Pinus Atas",
            mentor_present=True,
            report_status="needs_review",
        ),
        MentoringSession(
            id=uuid.UUID("66666666-6666-4666-8666-666666666602"),
            group_id=GROUP_SMP7_ID,
            week_id=WEEK_IDS[0],
            mentor_id=MENTOR_AISYAH_ID,
            session_date=datetime(2026, 7, 24, 16, 0, tzinfo=timezone.utc),
            location_note="Saung Bambu Tengah",
            mentor_present=True,
            report_status="queued",
        ),
    ]
    db.add_all(sessions)
    db.commit()


def _ensure_sqlite_columns() -> None:
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(institutions)")).fetchall()}
        if cols and "yaumiyah_mode" not in cols:
            conn.execute(
                text("ALTER TABLE institutions ADD COLUMN yaumiyah_mode VARCHAR(20) NOT NULL DEFAULT 'paper'")
            )


def init_dev_sqlite_db() -> None:
    """Create schema and seed local SQLite dev database if needed."""
    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_columns()
    with SessionLocal() as db:
        seed_initial_data(db)
