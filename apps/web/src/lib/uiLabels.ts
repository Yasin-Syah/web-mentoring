/**
 * Pemetaan seluruh kode/enum teknis menjadi bahasa Indonesia yang ramah guru,
 * mentor, dan admin Sekolah Alam Purwakarta.
 */

export const JOB_STATUS_LABELS: Record<string, string> = {
  queued: "Menunggu diproses...",
  processing: "Sedang memproses...",
  needs_review: "Perlu dicek mentor",
  verified: "Sudah dikonfirmasi",
  failed: "Gagal terbaca",
};

export const JOB_STATUS_BADGE_CLASS: Record<string, string> = {
  queued: "bg-stone-100 text-stone-700 border-stone-200",
  processing: "bg-amber-50 text-amber-800 border-amber-200",
  needs_review: "bg-amber-100 text-amber-900 border-amber-300",
  verified: "bg-emerald-100 text-emerald-800 border-emerald-300",
  failed: "bg-rose-100 text-rose-800 border-rose-300",
};

export const CELL_STATUS_LABELS: Record<string, string> = {
  done: "Terlaksana",
  missed: "Belum",
  ambiguous: "Kurang jelas (Cek)",
};

export const ATTENDANCE_LABELS: Record<string, string> = {
  hadir: "Hadir",
  izin: "Izin",
  sakit: "Sakit",
  alpa: "Tanpa Keterangan",
};

export const SENTIMENT_LABELS: Record<string, string> = {
  positif: "Semangat & Positif",
  netral: "Cukup Baik",
  butuh_perhatian: "Perlu Pendampingan",
};

export const RISK_CATEGORY_LABELS: Record<string, string> = {
  Stabil: "Konsisten",
  Waspada: "Perlu Perhatian",
  "Risiko Penurunan": "Prioritas Pendampingan",
};

export const RISK_CATEGORY_BADGE_CLASS: Record<string, string> = {
  Stabil: "bg-emerald-100 text-emerald-800 border-emerald-200",
  Waspada: "bg-amber-100 text-amber-900 border-amber-200",
  "Risiko Penurunan": "bg-rose-100 text-rose-800 border-rose-200",
};

export const QUADRANT_LABELS: Record<string, string> = {
  Teladan: "Teladan",
  Teoretis: "Perlu Pembiasaan",
  Praktisi: "Perlu Penguatan Materi",
  "Prioritas Intervensi": "Prioritas Pendampingan",
};

export const QUADRANT_DESCRIPTIONS: Record<string, string> = {
  Teladan: "Pemahaman materi tinggi & amalan harian terjaga",
  Teoretis: "Paham materi di kelas, perlu dorongan praktik ibadah",
  Praktisi: "Rajin beribadah harian, perlu penguatan pemahaman materi",
  "Prioritas Intervensi": "Butuh pendampingan lebih dekat pada materi dan amalan",
};

export const COMPREHENSION_SCALE_LABELS: Record<number, string> = {
  1: "Belum paham",
  2: "Perlu bimbingan",
  3: "Cukup paham",
  4: "Paham baik",
  5: "Sangat paham",
};

export const FEATURE_NAME_LABELS: Record<string, string> = {
  yaumiyah_completion_pct: "Capaian Amalan Harian",
  mandatory_prayer_pct: "Kedisiplinan Shalat Wajib",
  comprehension_score: "Pemahaman Materi",
  attendance_flag: "Kehadiran Mentoring",
  sentiment_score: "Sikap & Antusiasme",
  cognitive_behavioral_gap: "Keseimbangan Paham & Praktik",
};

export function getJobStatusLabel(status?: string | null): string {
  if (!status) return "Belum ada proses";
  return JOB_STATUS_LABELS[status] ?? status;
}

export function getJobStatusBadgeClass(status?: string | null): string {
  if (!status) return "bg-stone-100 text-stone-600 border-stone-200";
  return JOB_STATUS_BADGE_CLASS[status] ?? "bg-stone-100 text-stone-700 border-stone-200";
}

export function getCellStatusLabel(status?: string | null): string {
  if (!status) return "Belum";
  return CELL_STATUS_LABELS[status] ?? status;
}

export function getAttendanceLabel(attendance?: string | null): string {
  if (!attendance) return "Hadir";
  return ATTENDANCE_LABELS[attendance] ?? attendance;
}

export function getSentimentLabel(sentiment?: string | null): string {
  if (!sentiment) return "Cukup Baik";
  return SENTIMENT_LABELS[sentiment] ?? sentiment;
}

export function getRiskLabel(risk?: string | null): string {
  if (!risk) return "Konsisten";
  return RISK_CATEGORY_LABELS[risk] ?? risk;
}

export function getRiskBadgeClass(risk?: string | null): string {
  if (!risk) return "bg-emerald-100 text-emerald-800 border-emerald-200";
  return RISK_CATEGORY_BADGE_CLASS[risk] ?? "bg-stone-100 text-stone-700 border-stone-200";
}

export function getQuadrantLabel(quadrant?: string | null): string {
  if (!quadrant) return "Teladan";
  return QUADRANT_LABELS[quadrant] ?? quadrant;
}

export function getQuadrantDescription(quadrant?: string | null): string {
  if (!quadrant) return "";
  return QUADRANT_DESCRIPTIONS[quadrant] ?? "";
}

export function getComprehensionLabel(score?: number | null): string {
  if (!score) return "Belum dinilai";
  return COMPREHENSION_SCALE_LABELS[score] ?? `${score} dari 5`;
}

export function getFriendlyFeatureName(feature?: string | null): string {
  if (!feature) return "Faktor Pembinaan";
  return FEATURE_NAME_LABELS[feature] ?? feature.replaceAll("_", " ");
}

export function getGuidanceSuggestion(riskCategory?: string | null, studentName?: string): string {
  const nama = studentName || "ananda";
  if (riskCategory === "Risiko Penurunan") {
    return `Jadwalkan bincang hangat pribadi dengan ${nama} sebelum sesi pekan depan, pantau shalat wajib bersama orang tua, dan ulangi poin materi inti dengan contoh keseharian.`;
  }
  if (riskCategory === "Waspada") {
    return `Berikan apresiasi atas usaha ${nama}, lalu ajak refleksi ringan mengenai ibadah harian yang masih terlewat serta pastikan pemahaman materi pekan ini.`;
  }
  return `Pertahankan kebiasaan baik ${nama} dan beri ruang untuk menjadi teman sebaya yang memberi teladan di kelompoknya.`;
}

export const INSTITUTION_TYPE_LABELS: Record<string, string> = {
  sd: "SD",
  smp: "SMP",
  sma: "SMA",
  sekolah_terpadu: "Sekolah Terpadu",
  kampus: "Kampus / Universitas",
  umum: "Lembaga / Komunitas",
};

export function getInstitutionTypeLabel(type?: string | null): string {
  if (!type) return "Sekolah";
  return INSTITUTION_TYPE_LABELS[type] ?? type;
}

export interface InstitutionTerms {
  participant: string;
  participantPlural: string;
  idNumber: string;
  gradeLabel: string;
  groupLabel: string;
  institutionWord: string;
}

export function getInstitutionTerms(type?: string | null): InstitutionTerms {
  if (type === "kampus") {
    return {
      participant: "Mahasiswa",
      participantPlural: "Mahasiswa",
      idNumber: "NIM",
      gradeLabel: "Fakultas / Angkatan",
      groupLabel: "Halaqah",
      institutionWord: "Kampus",
    };
  }
  return {
    participant: "Siswa",
    participantPlural: "Siswa",
    idNumber: "NIS",
    gradeLabel: "Jenjang / Kelas",
    groupLabel: "Kelompok",
    institutionWord: "Sekolah",
  };
}

