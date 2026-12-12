# Panduan Deploy 100% Gratis (Tanpa Kartu Kredit) — Vercel + Supabase + Gemini

Seluruh komponen aplikasi berjalan **100% gratis tanpa kartu kredit**:
- **Database PostgreSQL & Storage:** **Supabase** (`smjhyrxioiqyxtplfwtl`) — *Sudah dibuat & diisi data awal*.
- **Backend API (`services/ai-engine`):** **Vercel Python Functions** (`web-mentoring-api`) — *Project Vercel sudah dibuat*.
- **Frontend Web (`apps/web`):** **Vercel Next.js** (`web-mentoring-sap`) — *Project Vercel sudah dibuat*.
- **Suara-ke-Teks & Ringkasan Siswa:** **Gemini API gratis** (`GEMINI_API_KEY` dari Google AI Studio).

---

## 1. Status Konfigurasi yang Sudah Otomatis Beres
1. **Supabase (`https://smjhyrxioiqyxtplfwtl.supabase.co`):**
   - Seluruh 12 tabel `public.*`, 5 tabel `dw.*`, dan bucket `mentoring-files` sudah dibuat & terisi data awal.
2. **Entrypoint Vercel Python Backend ([api/index.py](../api/index.py), [vercel.json](../vercel.json), [requirements.txt](../requirements.txt)):**
   - FastAPI diekspos untuk Vercel Python Functions tanpa `PyTorch`/`faster-whisper` (agar ringan di batas 500 MB Vercel).
   - Transkripsi suara dan ekstraksi laporan menggunakan `GEMINI_API_KEY`.
3. **Project Vercel:**
   - Backend **`web-mentoring-api`** (root directory repo `.`) dan Frontend **`web-mentoring-sap`** (`rootDirectory: apps/web`) sudah dibuat di akun Vercel Anda, lengkap dengan `NEXT_PUBLIC_API_URL=https://web-mentoring-api.vercel.app`.

---

## 2. Langkah Terakhir untuk Menyalakan (Sekitar 3 Menit)
1. **Commit & push** seluruh perubahan terbaru di komputer ini ke GitHub (`origin main`: `Yasin-Syah/web-mentoring`).
2. Ambil **API Key Gemini gratis** di **https://aistudio.google.com/apikey** → klik **Create API key**.
3. Ambil **Connection String Supabase (`Session Pooler`)**:
   - Buka Supabase Dashboard project `smjhyrxioiqyxtplfwtl` → klik **Connect** → pilih **Session pooler** → salin URL-nya → ubah awalan `postgresql://` menjadi `postgresql+psycopg://` dan isi password DB Anda.
4. Di **Vercel Dashboard → `web-mentoring-api`**:
   - **Settings → Git → Connect Git Repository** → pilih **`Yasin-Syah/web-mentoring`**.
   - **Settings → Environment Variables** → tambahkan 3 *Environment Variables* berikut:
     - `DATABASE_URL` = string `postgresql+psycopg://...pooler.supabase.com:5432/postgres`
     - `JWT_SECRET_KEY` = string acak panjang (min. 32 karakter)
     - `GEMINI_API_KEY` = API key dari Google AI Studio
   - Klik **Deployments → Redeploy**.
   - Uji buka `https://web-mentoring-api.vercel.app/health` → pastikan muncul `{"status":"ok","service":"ai-engine"}`.
5. Di **Vercel Dashboard → `web-mentoring-sap`**:
   - **Settings → Git → Connect Git Repository** → pilih **`Yasin-Syah/web-mentoring`** (pastikan **Root Directory** = `apps/web`).
   - Klik **Deployments → Redeploy**.
   - Buka **`https://web-mentoring-sap.vercel.app/login`** dan masuk dengan akun demo:
     - Admin: `admin@sekolahalampurwakarta.sch.id` / `password123`
     - Mentor SD-5: `salman@sekolahalampurwakarta.sch.id` / `password123`
