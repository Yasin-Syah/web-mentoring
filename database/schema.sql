CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- =========================================================
-- 1. SCHEMA PUBLIC (OLTP - WEB FULL-STACK & ASYNC AI)
-- =========================================================

CREATE TYPE user_role AS ENUM ('master_admin', 'admin_sekolah', 'mentor', 'wali_siswa');
CREATE TYPE institution_type AS ENUM ('sd', 'smp', 'sma', 'sekolah_terpadu', 'kampus', 'umum');
CREATE TYPE job_status AS ENUM ('queued', 'processing', 'needs_review', 'verified', 'failed');
CREATE TYPE cell_status AS ENUM ('done', 'missed', 'ambiguous');
CREATE TYPE attendance_type AS ENUM ('hadir', 'izin', 'sakit', 'alpa');
CREATE TYPE sentiment_type AS ENUM ('positif', 'netral', 'butuh_perhatian');

CREATE TABLE institutions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(30) UNIQUE NOT NULL,         -- contoh: 'SAP-PWK', 'ITB-SALMAN'
    name VARCHAR(150) NOT NULL,               -- contoh: 'Sekolah Alam Purwakarta'
    type institution_type NOT NULL DEFAULT 'sekolah_terpadu',
    city VARCHAR(80),
    yaumiyah_mode VARCHAR(20) NOT NULL DEFAULT 'paper' CHECK (yaumiyah_mode IN ('paper', 'web_daily', 'hybrid')),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role user_role NOT NULL,
    institution_id UUID REFERENCES institutions(id),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE mentoring_groups (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID REFERENCES institutions(id) NOT NULL,
    name VARCHAR(100) NOT NULL,               -- contoh: "Kelompok Saung Pinus - Kelas 5A"
    grade_level VARCHAR(20) NOT NULL,         -- contoh: "SD-5", "SMP-7", "FT-2025"
    mentor_id UUID REFERENCES users(id),
    academic_year VARCHAR(20) NOT NULL,       -- contoh: "2026/2027-Ganjil"
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE students (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID REFERENCES institutions(id) NOT NULL,
    nis VARCHAR(30) NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    aliases TEXT[] DEFAULT '{}',              -- nama panggilan untuk initial prompt Whisper & NER
    group_id UUID REFERENCES mentoring_groups(id),
    guardian_user_id UUID REFERENCES users(id),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (institution_id, nis)
);

CREATE TABLE academic_weeks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID REFERENCES institutions(id) NOT NULL,
    academic_year VARCHAR(20) NOT NULL,
    week_number INT NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    UNIQUE (institution_id, academic_year, week_number)
);

CREATE TABLE weekly_materials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID REFERENCES institutions(id) NOT NULL,
    week_id UUID REFERENCES academic_weeks(id) ON DELETE CASCADE,
    grade_level VARCHAR(20) NOT NULL,
    title VARCHAR(200) NOT NULL,
    key_objectives TEXT NOT NULL,             -- dipakai NLP untuk menilai pemahaman materi
    file_url TEXT,
    uploaded_by UUID REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE mentoring_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id UUID REFERENCES mentoring_groups(id) NOT NULL,
    week_id UUID REFERENCES academic_weeks(id) NOT NULL,
    mentor_id UUID REFERENCES users(id) NOT NULL,
    session_date TIMESTAMPTZ NOT NULL,
    location_note VARCHAR(120),               -- contoh: "Saung Bambu Atas"
    mentor_present BOOLEAN DEFAULT TRUE,
    raw_report_text TEXT,
    audio_file_url TEXT,
    transcript_text TEXT,
    report_status job_status DEFAULT 'queued',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (group_id, week_id)
);

CREATE TABLE yaumiyah_items (
    id SERIAL PRIMARY KEY,
    code VARCHAR(30) UNIQUE NOT NULL,
    label VARCHAR(120) NOT NULL,
    category VARCHAR(30) NOT NULL,
    sort_order INT NOT NULL
);

CREATE TABLE yaumiyah_submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id UUID REFERENCES students(id) NOT NULL,
    week_id UUID REFERENCES academic_weeks(id) NOT NULL,
    uploaded_by UUID REFERENCES users(id) NOT NULL,
    image_url TEXT NOT NULL,
    warped_image_url TEXT,
    status job_status DEFAULT 'queued',
    raw_ai_payload JSONB,
    verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (student_id, week_id)
);

CREATE TABLE yaumiyah_details (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id UUID REFERENCES yaumiyah_submissions(id) ON DELETE CASCADE,
    item_id INT REFERENCES yaumiyah_items(id) NOT NULL,
    day_of_week SMALLINT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    ai_status cell_status NOT NULL,
    ai_confidence REAL NOT NULL,
    final_status cell_status NOT NULL,
    UNIQUE (submission_id, item_id, day_of_week)
);

CREATE TABLE student_weekly_progress (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES mentoring_sessions(id) ON DELETE CASCADE,
    student_id UUID REFERENCES students(id) NOT NULL,
    week_id UUID REFERENCES academic_weeks(id) NOT NULL,
    attendance attendance_type DEFAULT 'hadir',
    comprehension_score SMALLINT CHECK (comprehension_score BETWEEN 1 AND 5),
    attitude_notes TEXT,
    sentiment sentiment_type DEFAULT 'netral',
    ambiguous_entity BOOLEAN DEFAULT FALSE,
    status job_status DEFAULT 'needs_review',
    verified_at TIMESTAMPTZ,
    UNIQUE (student_id, week_id)
);

CREATE TABLE ai_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_type VARCHAR(30) NOT NULL,            -- 'cv_omr', 'nlp_report', 'dl_predict'
    reference_id UUID NOT NULL,
    status job_status DEFAULT 'queued',
    payload JSONB,
    result JSONB,
    error_message TEXT,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE ai_evaluation_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    module VARCHAR(30) NOT NULL,              -- 'cv_omr', 'nlp_asr', 'nlp_ie', 'dl_forecast'
    reference_id UUID NOT NULL,
    raw_ai_output JSONB NOT NULL,
    human_verified_output JSONB NOT NULL,
    latency_ms INT,
    logged_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================================
-- 2. SCHEMA DW (KIMBALL STAR SCHEMA - BI & FEATURE STORE DL)
-- =========================================================

CREATE SCHEMA IF NOT EXISTS dw;

CREATE TABLE dw.dim_institution (
    institution_sk SERIAL PRIMARY KEY,
    institution_id UUID UNIQUE NOT NULL,
    code VARCHAR(30) NOT NULL,
    name VARCHAR(150) NOT NULL,
    type VARCHAR(30) NOT NULL,
    city VARCHAR(80)
);

CREATE TABLE dw.dim_week (
    week_sk SERIAL PRIMARY KEY,
    week_id UUID UNIQUE NOT NULL,
    institution_id UUID,
    academic_year VARCHAR(20) NOT NULL,
    week_number INT NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL
);

CREATE TABLE dw.dim_mentor (
    mentor_sk SERIAL PRIMARY KEY,
    mentor_id UUID UNIQUE NOT NULL,
    institution_id UUID,
    full_name VARCHAR(120) NOT NULL
);

CREATE TABLE dw.dim_material (
    material_sk SERIAL PRIMARY KEY,
    material_id UUID UNIQUE NOT NULL,
    institution_id UUID,
    grade_level VARCHAR(20) NOT NULL,
    title VARCHAR(200) NOT NULL
);

-- SCD Type 2 untuk melacak perpindahan kelompok atau mentor di tengah semester
CREATE TABLE dw.dim_student (
    student_sk SERIAL PRIMARY KEY,
    student_id UUID NOT NULL,
    institution_id UUID,
    nis VARCHAR(30) NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    grade_level VARCHAR(20) NOT NULL,
    group_name VARCHAR(100) NOT NULL,
    effective_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    effective_to TIMESTAMPTZ,
    is_current BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE dw.fact_weekly_mentoring (
    fact_id BIGSERIAL PRIMARY KEY,
    institution_sk INT REFERENCES dw.dim_institution(institution_sk),
    student_sk INT REFERENCES dw.dim_student(student_sk) NOT NULL,
    mentor_sk INT REFERENCES dw.dim_mentor(mentor_sk) NOT NULL,
    week_sk INT REFERENCES dw.dim_week(week_sk) NOT NULL,
    material_sk INT REFERENCES dw.dim_material(material_sk),
    yaumiyah_completion_pct REAL NOT NULL,    -- 0.0 s.d. 100.0
    mandatory_prayer_pct REAL NOT NULL,       -- khusus 5 shalat wajib
    comprehension_score SMALLINT,             -- skala 1-5 (setara 20-100%)
    cognitive_behavioral_gap REAL,            -- (comprehension_score * 20) - yaumiyah_completion_pct
    attendance_flag SMALLINT NOT NULL,        -- 1=hadir, 0=tidak hadir
    sentiment_score SMALLINT,                 -- -1, 0, +1
    predicted_next_week_pct REAL,             -- diisi oleh model GRU (AI414)
    risk_category VARCHAR(20),                -- 'Stabil', 'Waspada', 'Risiko Penurunan'
    loaded_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (student_sk, week_sk)
);
