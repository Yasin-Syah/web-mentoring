# AGENTS.md — Proyek Mentoring Islami Sekolah Alam Purwakarta

## Arsitektur & Batasan Wajib
1. Monorepo terdiri dari:
   - `apps/web`: Next.js (App Router, TypeScript strict, Tailwind CSS, Recharts).
   - `services/ai-engine`: Python 3.11+, FastAPI, Pydantic v2, OpenCV (contrib-aruco), PyTorch, faster-whisper, ReportLab.
   - `database`: PostgreSQL 16 (Transaksional + Schema `dw` untuk Kimball Star Schema).
2. Pola Eksekusi AI:
   - DILARANG menjalankan inferensi CV/NLP secara sinkron di endpoint HTTP utama. Semua pemrosesan file gambar/audio wajib membuat record di tabel `ai_jobs` dan mengembalikan `202 Accepted` beserta `job_id`.
   - DILARANG langsung menimpa data final siswa dari output AI. Output AI masuk ke status `needs_review` dan hanya pindah ke `verified` setelah mentor menekan konfirmasi di UI.
   - Setiap konfirmasi mentor WAJIB menulis pasangan `raw_ai_output` dan `mentor_verified_output` ke `ai_evaluation_logs` untuk kebutuhan riset evaluasi.
3. Standar Template OMR:
   - Koordinat grid pada `pdf_gen.py` dan `cv_omr/grid_mapper.py` WAJIB membaca satu file konfigurasi bersama (`shared/omr_layout_v1.json`) agar titik potong gambar tidak pernah meleset dari desain PDF.
   - Gunakan 4 ArUco Marker (`DICT_4X4_50`, ID 0, 1, 2, 3) pada empat sudut kotak referensi dan 1 QR Code untuk payload `{student_id, week_id, layout_version}`.
4. Standar Kode & Pengujian:
   - Setiap modul AI wajib memiliki skrip evaluasi (`eval_*.py`) yang menghasilkan metrik JSON & grafik untuk laporan mata kuliah.
   - Gunakan environment variables (`.env.example`) untuk seluruh kredensial database, storage, dan API key LLM.