-- =====================================================================
-- Seed Data: Program Mentoring Islami Sekolah Alam Purwakarta
-- Password default untuk seluruh akun demo: password123
-- =====================================================================

-- 1. Users (1 Admin Sekolah, 2 Mentor)
INSERT INTO users (id, full_name, email, password_hash, role, is_active) VALUES
    ('11111111-1111-4111-8111-111111111101', 'Ustadz Ahmad Fauzi', 'admin@sekolahalampurwakarta.sch.id', '$2b$12$sK8M5jPw/kcHgToIH782UOZswI.GVjB9KoJNgmZJ.ROUjnaetQkRa', 'admin_sekolah', TRUE),
    ('11111111-1111-4111-8111-111111111102', 'Ustadz Salman Al-Farisi', 'salman@sekolahalampurwakarta.sch.id', '$2b$12$sK8M5jPw/kcHgToIH782UOZswI.GVjB9KoJNgmZJ.ROUjnaetQkRa', 'mentor', TRUE),
    ('11111111-1111-4111-8111-111111111103', 'Ustadzah Aisyah Rahmawati', 'aisyah@sekolahalampurwakarta.sch.id', '$2b$12$sK8M5jPw/kcHgToIH782UOZswI.GVjB9KoJNgmZJ.ROUjnaetQkRa', 'mentor', TRUE)
ON CONFLICT (email) DO NOTHING;

-- 2. Mentoring Groups (Kelas 5 SD & Kelas 7 SMP)
INSERT INTO mentoring_groups (id, name, grade_level, mentor_id, academic_year) VALUES
    ('22222222-2222-4222-8222-222222222201', 'Kelompok Saung Pinus - Kelas 5 SD', 'SD-5', '11111111-1111-4111-8111-111111111102', '2026/2027-Ganjil'),
    ('22222222-2222-4222-8222-222222222202', 'Kelompok Saung Bambu - Kelas 7 SMP', 'SMP-7', '11111111-1111-4111-8111-111111111103', '2026/2027-Ganjil')
ON CONFLICT (id) DO NOTHING;

-- 3. Students (10 Siswa dengan array aliases untuk NER & Whisper prompt)
INSERT INTO students (id, nis, full_name, aliases, group_id, is_active) VALUES
    ('33333333-3333-4333-8333-333333333301', 'SAP-2026-501', 'Muhammad Farhan Pratama', ARRAY['Farhan', 'Aan'], '22222222-2222-4222-8222-222222222201', TRUE),
    ('33333333-3333-4333-8333-333333333302', 'SAP-2026-502', 'Zayd Abdurrahman', ARRAY['Zayd', 'Zaid'], '22222222-2222-4222-8222-222222222201', TRUE),
    ('33333333-3333-4333-8333-333333333303', 'SAP-2026-503', 'Rayyan Al-Fatih', ARRAY['Rayyan', 'Yan'], '22222222-2222-4222-8222-222222222201', TRUE),
    ('33333333-3333-4333-8333-333333333304', 'SAP-2026-504', 'Bintang Ramadhan', ARRAY['Bintang', 'Bin'], '22222222-2222-4222-8222-222222222201', TRUE),
    ('33333333-3333-4333-8333-333333333305', 'SAP-2026-505', 'Daffa Hakim Nugroho', ARRAY['Daffa', 'Daf'], '22222222-2222-4222-8222-222222222201', TRUE),
    ('33333333-3333-4333-8333-333333333306', 'SAP-2026-701', 'Aisyah Zahra Salsabila', ARRAY['Zahra', 'Ara'], '22222222-2222-4222-8222-222222222202', TRUE),
    ('33333333-3333-4333-8333-333333333307', 'SAP-2026-702', 'Nayla Putri Azzahra', ARRAY['Nayla', 'Nay'], '22222222-2222-4222-8222-222222222202', TRUE),
    ('33333333-3333-4333-8333-333333333308', 'SAP-2026-703', 'Khadijah Salma Fitria', ARRAY['Salma', 'Ima'], '22222222-2222-4222-8222-222222222202', TRUE),
    ('33333333-3333-4333-8333-333333333309', 'SAP-2026-704', 'Hana Humaira', ARRAY['Hana', 'Humaira'], '22222222-2222-4222-8222-222222222202', TRUE),
    ('33333333-3333-4333-8333-333333333310', 'SAP-2026-705', 'Bilqis Nurul Izzah', ARRAY['Bilqis', 'Iqis'], '22222222-2222-4222-8222-222222222202', TRUE)
ON CONFLICT (nis) DO NOTHING;

-- 4. Yaumiyah Items (Persis sama dengan shared/omr_layout_v1.json)
INSERT INTO yaumiyah_items (code, label, category, sort_order) VALUES
    ('SUBUH', 'Shalat Subuh', 'wajib', 1),
    ('DZUHUR', 'Shalat Dzuhur', 'wajib', 2),
    ('ASHAR', 'Shalat Ashar', 'wajib', 3),
    ('MAGHRIB', 'Shalat Maghrib', 'wajib', 4),
    ('ISYA', 'Shalat Isya', 'wajib', 5),
    ('DHUHA', 'Shalat Dhuha', 'sunnah', 6),
    ('TILAWAH', 'Tilawah Al-Quran', 'quran', 7),
    ('MURAJAAH', 'Murajaah Hafalan', 'quran', 8),
    ('BIRRUL', 'Membantu Orang Tua', 'akhlak', 9),
    ('ADAB', 'Menjaga Kebersihan & Adab', 'akhlak', 10)
ON CONFLICT (code) DO NOTHING;

-- 5. Academic Weeks (4 Pekan)
INSERT INTO academic_weeks (id, academic_year, week_number, start_date, end_date) VALUES
    ('44444444-4444-4444-8444-444444444401', '2026/2027-Ganjil', 1, '2026-07-20', '2026-07-26'),
    ('44444444-4444-4444-8444-444444444402', '2026/2027-Ganjil', 2, '2026-07-27', '2026-08-02'),
    ('44444444-4444-4444-8444-444444444403', '2026/2027-Ganjil', 3, '2026-08-03', '2026-08-09'),
    ('44444444-4444-4444-8444-444444444404', '2026/2027-Ganjil', 4, '2026-08-10', '2026-08-16')
ON CONFLICT (academic_year, week_number) DO NOTHING;

-- 6. Weekly Materials (4 Materi Pekanan)
INSERT INTO weekly_materials (id, week_id, grade_level, title, key_objectives, uploaded_by) VALUES
    ('55555555-5555-4555-8555-555555555501', '44444444-4444-4444-8444-444444444401', 'SD-5', 'Adab Menjaga Shalat Lima Waktu di Awal Waktu', 'Siswa memahami keutamaan shalat di awal waktu, tata cara wudhu tertib, dan berlatih membiasakan shalat Subuh berjamaah.', '11111111-1111-4111-8111-111111111101'),
    ('55555555-5555-4555-8555-555555555502', '44444444-4444-4444-8444-444444444401', 'SMP-7', 'Membangun Kesadaran Shalat Khusyuk & Amanah', 'Siswa mampu merefleksikan makna bacaan shalat serta menunjukkan sikap amanah dalam tugas sekolah dan rumah.', '11111111-1111-4111-8111-111111111101'),
    ('55555555-5555-4555-8555-555555555503', '44444444-4444-4444-8444-444444444402', 'SD-5', 'Birrul Walidain & Merawat Kebersihan Lingkungan Saung', 'Siswa mempraktikkan minimal satu bantuan harian kepada orang tua dan menjaga kebersihan area belajar alam.', '11111111-1111-4111-8111-111111111101'),
    ('55555555-5555-4555-8555-555555555504', '44444444-4444-4444-8444-444444444402', 'SMP-7', 'Etika Pergaulan Islami & Komitmen Tilawah Harian', 'Siswa menjaga lisan yang santun kepada teman sebaya serta menargetkan tilawah minimal satu halaman setiap hari.', '11111111-1111-4111-8111-111111111101')
ON CONFLICT (id) DO NOTHING;

-- 7. Initial Mentoring Sessions (Absensi Mentor Pekan 1)
INSERT INTO mentoring_sessions (id, group_id, week_id, mentor_id, session_date, location_note, mentor_present, report_status) VALUES
    ('66666666-6666-4666-8666-666666666601', '22222222-2222-4222-8222-222222222201', '44444444-4444-4444-8444-444444444401', '11111111-1111-4111-8111-111111111102', '2026-07-24T15:30:00Z', 'Saung Pinus Atas', TRUE, 'needs_review'),
    ('66666666-6666-4666-8666-666666666602', '22222222-2222-4222-8222-222222222202', '44444444-4444-4444-8444-444444444401', '11111111-1111-4111-8111-111111111103', '2026-07-24T16:00:00Z', 'Saung Bambu Tengah', TRUE, 'queued')
ON CONFLICT (group_id, week_id) DO NOTHING;
