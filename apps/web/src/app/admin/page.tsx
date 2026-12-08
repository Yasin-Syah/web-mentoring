"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  BarChart3,
  BookPlus,
  CalendarCheck2,
  Download,
  FileText,
  Loader2,
  LogOut,
  Printer,
  Trees,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AcademicWeek,
  AttendanceRecord,
  MentoringGroup,
  WeeklyMaterial,
  createAdminMaterial,
  downloadPdfBlob,
  fetchAdminAttendance,
  fetchAdminGroups,
  fetchAdminMaterials,
  fetchWeeks,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

const BI_PREVIEW_DATA = [
  { pekan: "Pekan 1", yaumiyah: 84, pemahaman: 80 },
  { pekan: "Pekan 2", yaumiyah: 88, pemahaman: 86 },
  { pekan: "Pekan 3", yaumiyah: 79, pemahaman: 82 },
  { pekan: "Pekan 4 (Prediksi GRU)", yaumiyah: 86, pemahaman: 88 },
];

export default function AdminDashboardPage() {
  const { user, isLoading, logout } = useAuth();
  const router = useRouter();

  const [weeks, setWeeks] = useState<AcademicWeek[]>([]);
  const [materials, setMaterials] = useState<WeeklyMaterial[]>([]);
  const [attendance, setAttendance] = useState<AttendanceRecord[]>([]);
  const [groups, setGroups] = useState<MentoringGroup[]>([]);
  const [loadingData, setLoadingData] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Material upload form
  const [selectedWeekId, setSelectedWeekId] = useState("");
  const [gradeLevel, setGradeLevel] = useState("SD-5");
  const [title, setTitle] = useState("");
  const [keyObjectives, setKeyObjectives] = useState("");
  const [savingMaterial, setSavingMaterial] = useState(false);

  // PDF export controls
  const [pdfGroupId, setPdfGroupId] = useState("");
  const [pdfWeekId, setPdfWeekId] = useState("");
  const [downloadingPdf, setDownloadingPdf] = useState<string | null>(null);

  useEffect(() => {
    if (isLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    if (user.role !== "admin_sekolah") {
      router.replace("/mentor/sesi/44444444-4444-4444-8444-444444444401");
      return;
    }

    const loadAll = async () => {
      setLoadingData(true);
      try {
        const [wRes, mRes, aRes, gRes] = await Promise.all([
          fetchWeeks(),
          fetchAdminMaterials(),
          fetchAdminAttendance(),
          fetchAdminGroups(),
        ]);
        setWeeks(wRes);
        setMaterials(mRes);
        setAttendance(aRes);
        setGroups(gRes);
        if (wRes[0]) {
          setSelectedWeekId(wRes[0].id);
          setPdfWeekId(wRes[0].id);
        }
        if (gRes[0]) {
          setPdfGroupId(gRes[0].id);
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Gagal memuat data admin");
      } finally {
        setLoadingData(false);
      }
    };
    loadAll();
  }, [user, isLoading, router]);

  const handleCreateMaterial = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedWeekId) return;
    setSavingMaterial(true);
    setErrorMsg(null);
    try {
      const created = await createAdminMaterial({
        week_id: selectedWeekId,
        grade_level: gradeLevel,
        title,
        key_objectives: keyObjectives,
      });
      setMaterials((prev) => [...prev, created]);
      setTitle("");
      setKeyObjectives("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan materi");
    } finally {
      setSavingMaterial(false);
    }
  };

  const handleBulkPdfDownload = async () => {
    if (!pdfGroupId || !pdfWeekId) return;
    const grp = groups.find((g) => g.id === pdfGroupId);
    const wk = weeks.find((w) => w.id === pdfWeekId);
    setDownloadingPdf("bulk");
    try {
      await downloadPdfBlob(
        `/api/v1/templates/yaumiyah/group/${pdfGroupId}/${pdfWeekId}/pdf`,
        `yaumiyah_${grp?.grade_level ?? "kelompok"}_pekan_${wk?.week_number ?? 1}.pdf`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengunduh PDF kelompok");
    } finally {
      setDownloadingPdf(null);
    }
  };

  const handleStudentPdfDownload = async (studentId: string, nis: string) => {
    if (!pdfWeekId) return;
    const wk = weeks.find((w) => w.id === pdfWeekId);
    setDownloadingPdf(studentId);
    try {
      await downloadPdfBlob(
        `/api/v1/templates/yaumiyah/${studentId}/${pdfWeekId}/pdf`,
        `yaumiyah_${nis}_pekan_${wk?.week_number ?? 1}.pdf`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengunduh PDF siswa");
    } finally {
      setDownloadingPdf(null);
    }
  };

  if (isLoading || loadingData) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-700" />
      </div>
    );
  }

  const selectedPdfGroup = groups.find((g) => g.id === pdfGroupId);

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-700 text-white">
              <Trees className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900">Dashboard Admin Sekolah</h1>
              <p className="text-xs text-slate-500">
                {user?.full_name} • Sekolah Alam Purwakarta
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/admin/analytics"
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
            >
              <BarChart3 className="h-3.5 w-3.5" />
              Dashboard BI &amp; Prediksi GRU
            </Link>
            {weeks[0] && (
              <Link
                href={`/mentor/sesi/${weeks[0].id}`}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Pratinjau UI Mentor
              </Link>
            )}
            <button
              onClick={logout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-red-50 hover:text-red-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Keluar
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        {errorMsg && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {errorMsg}
          </div>
        )}

        {/* Section 1: Cetak Massal PDF Amalan Yaumiyah */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-4">
            <div className="flex items-center gap-2.5">
              <Printer className="h-5 w-5 text-emerald-700" />
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Cetak Lembar Mutaba&apos;ah Yaumiyah (OMR + ArUco + QR)
                </h2>
                <p className="text-xs text-slate-500">
                  Koordinat grid 10x7 dan 4 ArUco Marker membaca langsung dari shared/omr_layout_v1.json.
                </p>
              </div>
            </div>
            <button
              onClick={handleBulkPdfDownload}
              disabled={downloadingPdf === "bulk" || !pdfGroupId || !pdfWeekId}
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white transition hover:bg-emerald-800 disabled:opacity-60"
            >
              {downloadingPdf === "bulk" ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Download className="h-4 w-4" />
              )}
              Unduh PDF Massal Kelompok
            </button>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Pilih Kelompok</label>
              <select
                value={pdfGroupId}
                onChange={(e) => setPdfGroupId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
              >
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} ({g.students.length} siswa)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Pilih Pekan Akademik</label>
              <select
                value={pdfWeekId}
                onChange={(e) => setPdfWeekId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
              >
                {weeks.map((w) => (
                  <option key={w.id} value={w.id}>
                    Pekan {w.week_number} ({w.start_date} s.d. {w.end_date})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedPdfGroup && (
            <div className="mt-4">
              <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-600">
                <Users className="h-3.5 w-3.5" />
                Unduh Satuan per Siswa ({selectedPdfGroup.students.length} siswa):
              </p>
              <div className="flex flex-wrap gap-2">
                {selectedPdfGroup.students.map((s) => (
                  <button
                    key={s.id}
                    onClick={() => handleStudentPdfDownload(s.id, s.nis)}
                    disabled={downloadingPdf === s.id}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:border-emerald-300 hover:bg-emerald-50"
                  >
                    {downloadingPdf === s.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-emerald-700" />
                    ) : (
                      <FileText className="h-3.5 w-3.5 text-emerald-700" />
                    )}
                    {s.full_name}
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>

        {/* Section 2: Materi Pekanan & Absensi Mentor */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center gap-2">
              <BookPlus className="h-5 w-5 text-emerald-700" />
              <h2 className="text-base font-bold text-slate-900">Unggah Materi Mentoring Pekanan</h2>
            </div>
            <form onSubmit={handleCreateMaterial} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">Pekan</label>
                  <select
                    value={selectedWeekId}
                    onChange={(e) => setSelectedWeekId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-800"
                  >
                    {weeks.map((w) => (
                      <option key={w.id} value={w.id}>
                        Pekan {w.week_number}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">Jenjang</label>
                  <select
                    value={gradeLevel}
                    onChange={(e) => setGradeLevel(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-800"
                  >
                    <option value="SD-5">SD-5</option>
                    <option value="SMP-7">SMP-7</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Judul Materi</label>
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Contoh: Adab Berteman & Menjaga Lisan"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Target Capaian Kunci (untuk Evaluasi NLP)
                </label>
                <textarea
                  rows={2}
                  required
                  value={keyObjectives}
                  onChange={(e) => setKeyObjectives(e.target.value)}
                  placeholder="Siswa mampu menyebutkan contoh ucapan yang baik dan mempraktikkannya di kelas."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                disabled={savingMaterial}
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
              >
                {savingMaterial && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Simpan Materi Pekanan
              </button>
            </form>

            <div className="mt-5 space-y-2 border-t border-slate-100 pt-4">
              <p className="text-xs font-semibold text-slate-600">Daftar Kurikulum Terdaftar ({materials.length})</p>
              <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                {materials.map((mat) => (
                  <div key={mat.id} className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900">{mat.title}</span>
                      <span className="rounded bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                        Pekan {mat.week_number ?? "-"} • {mat.grade_level}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-600">{mat.key_objectives}</p>
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center gap-2">
              <CalendarCheck2 className="h-5 w-5 text-emerald-700" />
              <h2 className="text-base font-bold text-slate-900">Rekap Absensi Mentor & Status Sesi</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-2">Pekan</th>
                    <th className="py-2 pr-2">Mentor</th>
                    <th className="py-2 pr-2">Kelompok</th>
                    <th className="py-2 pr-2">Kehadiran</th>
                    <th className="py-2">Laporan AI</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {attendance.map((row) => (
                    <tr key={row.session_id}>
                      <td className="py-2.5 pr-2 font-semibold text-slate-800">P{row.week_number}</td>
                      <td className="py-2.5 pr-2 text-slate-700">{row.mentor_name}</td>
                      <td className="py-2.5 pr-2 text-slate-600">
                        <div>{row.group_name}</div>
                        <div className="text-[11px] text-slate-400">{row.location_note || "-"}</div>
                      </td>
                      <td className="py-2.5 pr-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            row.mentor_present
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-red-100 text-red-700"
                          }`}
                        >
                          {row.mentor_present ? "Hadir" : "Absen"}
                        </span>
                      </td>
                      <td className="py-2.5">
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                          {row.report_status}
                        </span>
                      </td>
                    </tr>
                  ))}
                  {attendance.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-slate-400">
                        Belum ada catatan absensi sesi mentor.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>

        {/* Section 3: Dashboard BI Preview */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <BarChart3 className="h-5 w-5 text-emerald-700" />
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Pratinjau Dashboard Business Intelligence (Kimball Star Schema & GRU Forecast)
                </h2>
                <p className="text-xs text-slate-500">
                  Integrasi penuh dengan dw.fact_weekly_mentoring dan prediksi risiko GRU aktif pada Fase 4.
                </p>
              </div>
            </div>
            <span className="rounded-full bg-amber-100 px-2.5 py-1 text-[11px] font-semibold text-amber-800">
              Placeholder Fase 1
            </span>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={BI_PREVIEW_DATA}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="pekan" tick={{ fontSize: 12 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="yaumiyah" name="Capaian Yaumiyah (%)" fill="#047857" radius={[6, 6, 0, 0]} />
                <Bar dataKey="pemahaman" name="Skor Pemahaman (%)" fill="#0ea5e9" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </main>
    </div>
  );
}
