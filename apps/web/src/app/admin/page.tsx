"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  BarChart3,
  BookPlus,
  CalendarCheck2,
  Download,
  ExternalLink,
  FileText,
  Loader2,
  Printer,
  Users,
} from "lucide-react";
import {
  AcademicWeek,
  AttendanceRecord,
  MentoringGroup,
  WeeklyMaterial,
  YaumiyahMode,
  downloadPdfBlob,
  fetchAdminAttendance,
  fetchAdminGroups,
  fetchAdminMaterials,
  fetchAdminSettings,
  fetchWeeks,
  resolveStorageUrl,
  updateAdminSettings,
  uploadAdminMaterial,
} from "@/lib/api";
import { AdminHeader } from "@/components/AdminHeader";
import { useAuth } from "@/lib/auth";
import { getInstitutionTerms, getJobStatusBadgeClass, getJobStatusLabel } from "@/lib/uiLabels";

export default function AdminDashboardPage() {
  const { user, activeInstitution, updateActiveInstitution, isLoading, logout } = useAuth();
  const router = useRouter();
  const terms = getInstitutionTerms(activeInstitution?.type);

  const [weeks, setWeeks] = useState<AcademicWeek[]>([]);
  const [materials, setMaterials] = useState<WeeklyMaterial[]>([]);
  const [attendance, setAttendance] = useState<AttendanceRecord[]>([]);
  const [groups, setGroups] = useState<MentoringGroup[]>([]);
  const [yaumiyahMode, setYaumiyahMode] = useState<YaumiyahMode>(
    (activeInstitution?.yaumiyah_mode as YaumiyahMode) || "paper",
  );
  const [savingSettings, setSavingSettings] = useState(false);
  const [loadingData, setLoadingData] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Form materi pekanan
  const [selectedWeekId, setSelectedWeekId] = useState("");
  const [gradeLevel, setGradeLevel] = useState("SD-5");
  const [title, setTitle] = useState("");
  const [keyObjectives, setKeyObjectives] = useState("");
  const [materialPdfFile, setMaterialPdfFile] = useState<File | null>(null);
  const materialFileInputRef = useRef<HTMLInputElement | null>(null);
  const [savingMaterial, setSavingMaterial] = useState(false);

  // Unduh PDF lembar amalan
  const [pdfGroupId, setPdfGroupId] = useState("");
  const [pdfWeekId, setPdfWeekId] = useState("");
  const [downloadingPdf, setDownloadingPdf] = useState<string | null>(null);

  useEffect(() => {
    if (isLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    if (user.role === "master_admin" && !activeInstitution) {
      router.replace("/master");
      return;
    }
    if (user.role !== "admin_sekolah" && user.role !== "master_admin") {
      router.replace("/");
      return;
    }

    const loadAll = async () => {
      setLoadingData(true);
      try {
        const [wRes, mRes, aRes, gRes, sRes] = await Promise.all([
          fetchWeeks(),
          fetchAdminMaterials(),
          fetchAdminAttendance(),
          fetchAdminGroups(),
          fetchAdminSettings(),
        ]);
        setWeeks(wRes);
        setMaterials(mRes);
        setAttendance(aRes);
        setGroups(gRes);
        setYaumiyahMode(sRes.yaumiyah_mode);
        if (wRes[0]) {
          setSelectedWeekId(wRes[0].id);
          setPdfWeekId(wRes[0].id);
        }
        if (gRes[0]) {
          setPdfGroupId(gRes[0].id);
          setGradeLevel(gRes[0].grade_level);
        } else if (activeInstitution?.type === "kampus") {
          setGradeLevel("FT-2025");
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Gagal memuat data pengelolaan");
      } finally {
        setLoadingData(false);
      }
    };
    loadAll();
  }, [user, activeInstitution, isLoading, router]);

  const handleCreateMaterial = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedWeekId) return;
    setSavingMaterial(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const created = await uploadAdminMaterial({
        week_id: selectedWeekId,
        grade_level: gradeLevel,
        title,
        key_objectives: keyObjectives,
        file: materialPdfFile,
      });
      setMaterials((prev) => [...prev, created]);
      setTitle("");
      setKeyObjectives("");
      setMaterialPdfFile(null);
      if (materialFileInputRef.current) {
        materialFileInputRef.current.value = "";
      }
      setSuccessMsg(
        created.file_url
          ? "Materi pekanan beserta lampiran PDF berhasil disimpan dan siap dibaca mentor."
          : "Materi pekanan berhasil ditambahkan dan siap dibaca oleh mentor.",
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan materi");
    } finally {
      setSavingMaterial(false);
    }
  };

  const handleSaveSettings = async () => {
    setSavingSettings(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await updateAdminSettings({ yaumiyah_mode: yaumiyahMode });
      setYaumiyahMode(updated.yaumiyah_mode);
      updateActiveInstitution({ yaumiyah_mode: updated.yaumiyah_mode });
      const labelMap: Record<YaumiyahMode, string> = {
        paper: "Kertas (Foto Lembar)",
        web_daily: "Web Harian (Tanpa Kertas)",
        hybrid: "Keduanya (Fleksibel)",
      };
      setSuccessMsg(
        `Pengaturan mode mutaba'ah berhasil disimpan: ${labelMap[updated.yaumiyah_mode]}.`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan pengaturan instansi");
    } finally {
      setSavingSettings(false);
    }
  };

  const handleBulkPdfDownload = async () => {
    if (!pdfGroupId || !pdfWeekId) return;
    const grp = groups.find((g) => g.id === pdfGroupId);
    const wk = weeks.find((w) => w.id === pdfWeekId);
    setDownloadingPdf("bulk");
    setErrorMsg(null);
    try {
      await downloadPdfBlob(
        `/api/v1/templates/yaumiyah/group/${pdfGroupId}/${pdfWeekId}/pdf`,
        `lembar_amalan_${grp?.grade_level ?? "kelompok"}_pekan_${wk?.week_number ?? 1}.pdf`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengunduh berkas PDF kelompok");
    } finally {
      setDownloadingPdf(null);
    }
  };

  const handleStudentPdfDownload = async (studentId: string, nis: string) => {
    if (!pdfWeekId) return;
    const wk = weeks.find((w) => w.id === pdfWeekId);
    setDownloadingPdf(studentId);
    setErrorMsg(null);
    try {
      await downloadPdfBlob(
        `/api/v1/templates/yaumiyah/${studentId}/${pdfWeekId}/pdf`,
        `lembar_amalan_${nis}_pekan_${wk?.week_number ?? 1}.pdf`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengunduh berkas PDF siswa");
    } finally {
      setDownloadingPdf(null);
    }
  };

  if (isLoading || loadingData) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5]">
        <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white px-5 py-3.5 shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-medium text-stone-700">Memuat halaman pengelolaan...</span>
        </div>
      </div>
    );
  }

  const selectedPdfGroup = groups.find((g) => g.id === pdfGroupId);
  const presetGrades =
    activeInstitution?.type === "kampus"
      ? ["FT-2025", "FEB-2025", "FMIPA-2025", "FKIP-2025", "UMUM"]
      : ["SD-1", "SD-2", "SD-3", "SD-4", "SD-5", "SD-6", "SMP-7", "SMP-8", "SMP-9"];
  const gradeOptions = Array.from(new Set([...groups.map((g) => g.grade_level), ...presetGrades]));

  return (
    <div className="min-h-screen bg-[#FAF8F5] pb-14">
      <AdminHeader userName={user?.full_name} onLogout={logout} />

      <main className="mx-auto max-w-6xl space-y-6 px-4 pt-6 sm:px-6">
        {successMsg && (
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
            {successMsg}
          </div>
        )}
        {errorMsg && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
            {errorMsg}
          </div>
        )}

        {/* Pintasan ke Laporan Perkembangan & Pratinjau Mentor */}
        <section className="flex flex-col gap-4 rounded-2xl border border-emerald-200 bg-white p-5 shadow-sm sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-800">
              <BarChart3 className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-stone-900">
                Pantau Perkembangan Ibadah &amp; Pemahaman Siswa
              </h2>
              <p className="mt-0.5 text-xs text-stone-600">
                Lihat peta keseimbangan pemahaman-praktik, daftar siswa prioritas pendampingan, dan perkiraan pekan depan.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {weeks[0] && (
              <Link
                href={`/mentor/sesi/${weeks[0].id}`}
                className="rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2.5 text-xs font-semibold text-stone-700 transition hover:bg-stone-100"
              >
                Pratinjau Halaman Mentor
              </Link>
            )}
            <Link
              href="/admin/analytics"
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900"
            >
              Buka Laporan &amp; Perkembangan
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </section>

        {/* Pengaturan Mode Mutaba'ah Harian */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-3 border-b border-stone-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-base font-bold text-stone-900">
                Pengaturan Mode Mutaba&apos;ah Harian
              </h2>
              <p className="mt-0.5 text-xs text-stone-500">
                Atur cara pengisian amalan harian untuk seluruh mentor dan {terms.participantPlural.toLowerCase()} di {activeInstitution?.name || "instansi ini"}.
              </p>
            </div>
            <button
              type="button"
              onClick={handleSaveSettings}
              disabled={savingSettings}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60"
            >
              {savingSettings && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Simpan Pengaturan
            </button>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
            {(
              [
                {
                  value: "paper" as YaumiyahMode,
                  title: "Kertas (Scan Foto)",
                  desc: "Gunakan lembar mutaba'ah cetak. Mentor memotret lembar mingguan untuk dibaca sistem.",
                },
                {
                  value: "web_daily" as YaumiyahMode,
                  title: "Web Harian (Tanpa Kertas)",
                  desc: "Siswa/wali dan mentor langsung mencentang amalan setiap hari di web tanpa perlu mencetak kertas.",
                },
                {
                  value: "hybrid" as YaumiyahMode,
                  title: "Keduanya (Fleksibel)",
                  desc: "Mentor bisa memilih input harian lewat web atau memotret lembar kertas sesuai kondisi kelompok.",
                },
              ]
            ).map((opt) => {
              const selected = yaumiyahMode === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setYaumiyahMode(opt.value)}
                  className={`flex flex-col items-start rounded-2xl border p-4 text-left transition ${
                    selected
                      ? "border-emerald-700 bg-emerald-50/70 ring-1 ring-emerald-200"
                      : "border-stone-200 bg-stone-50/40 hover:border-stone-300 hover:bg-white"
                  }`}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span className="text-sm font-bold text-stone-900">{opt.title}</span>
                    <span
                      className={`h-4 w-4 rounded-full border-2 ${
                        selected ? "border-emerald-700 bg-emerald-700" : "border-stone-300 bg-white"
                      }`}
                    />
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-stone-600">{opt.desc}</p>
                </button>
              );
            })}
          </div>
        </section>

        {/* Bagian 1: Cetak Lembar Amalan Harian Siswa */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          {yaumiyahMode === "web_daily" && (
            <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5 text-xs text-emerald-900">
              Mode <strong>Web Harian (Tanpa Kertas)</strong> sedang aktif. Cetak PDF tetap tersedia jika sewaktu-waktu dibutuhkan sebagai arsip.
            </div>
          )}
          <div className="flex flex-col gap-4 border-b border-stone-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-stone-100 text-emerald-800">
                <Printer className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-stone-900">
                  Cetak Lembar Amalan Harian Siswa
                </h2>
                <p className="mt-0.5 text-xs text-stone-500">
                  Unduh lembar mutaba&apos;ah yaumiyah siap cetak untuk dibagikan kepada siswa di setiap kelompok.
                </p>
              </div>
            </div>
            <button
              onClick={handleBulkPdfDownload}
              disabled={downloadingPdf === "bulk" || !pdfGroupId || !pdfWeekId}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60"
            >
              {downloadingPdf === "bulk" ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Download className="h-4 w-4" />
              )}
              Unduh Lembar Amalan (PDF)
            </button>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                Pilih Kelompok
              </label>
              <select
                value={pdfGroupId}
                onChange={(e) => setPdfGroupId(e.target.value)}
                className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none focus:border-emerald-700"
              >
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} ({g.students.length} siswa)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                Pilih Pekan Mentoring
              </label>
              <select
                value={pdfWeekId}
                onChange={(e) => setPdfWeekId(e.target.value)}
                className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none focus:border-emerald-700"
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
              <p className="mb-2.5 flex items-center gap-1.5 text-xs font-semibold text-stone-600">
                <Users className="h-3.5 w-3.5 text-emerald-700" />
                Atau unduh satuan per siswa ({selectedPdfGroup.students.length} siswa):
              </p>
              <div className="flex flex-wrap gap-2">
                {selectedPdfGroup.students.map((s) => (
                  <button
                    key={s.id}
                    onClick={() => handleStudentPdfDownload(s.id, s.nis)}
                    disabled={downloadingPdf === s.id}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-xs font-medium text-stone-700 transition hover:border-emerald-300 hover:bg-emerald-50"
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

        {/* Bagian 2: Materi Pekanan & Rekap Kehadiran Mentor */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center gap-2.5">
              <BookPlus className="h-5 w-5 text-emerald-700" />
              <h2 className="text-base font-bold text-stone-900">
                Atur Materi Mentoring Pekanan
              </h2>
            </div>
            <form onSubmit={handleCreateMaterial} className="space-y-3.5">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-stone-700">Pekan</label>
                  <select
                    value={selectedWeekId}
                    onChange={(e) => setSelectedWeekId(e.target.value)}
                    className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2.5 text-xs font-medium text-stone-800 outline-none focus:border-emerald-700"
                  >
                    {weeks.map((w) => (
                      <option key={w.id} value={w.id}>
                        Pekan {w.week_number}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                    {terms.gradeLabel}
                  </label>
                  <select
                    value={gradeLevel}
                    onChange={(e) => setGradeLevel(e.target.value)}
                    className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2.5 text-xs font-medium text-stone-800 outline-none focus:border-emerald-700"
                  >
                    {gradeOptions.map((grade) => (
                      <option key={grade} value={grade}>
                        {grade}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                  Judul Materi
                </label>
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Contoh: Adab Berteman & Menjaga Lisan"
                  className="w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                  Target Pemahaman &amp; Sikap Siswa
                </label>
                <textarea
                  rows={2}
                  required
                  value={keyObjectives}
                  onChange={(e) => setKeyObjectives(e.target.value)}
                  placeholder="Siswa mampu menyebutkan contoh ucapan yang baik dan mempraktikkannya bersama teman."
                  className="w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                  Lampiran Materi (PDF, opsional — maks. 15 MB)
                </label>
                <input
                  ref={materialFileInputRef}
                  type="file"
                  accept="application/pdf,.pdf"
                  onChange={(e) => setMaterialPdfFile(e.target.files?.[0] ?? null)}
                  className="block w-full rounded-xl border border-dashed border-stone-300 bg-stone-50 p-2.5 text-xs text-stone-600 file:mr-3 file:rounded-lg file:border-0 file:bg-emerald-800 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white hover:file:bg-emerald-900"
                />
                {materialPdfFile && (
                  <p className="mt-1 text-[11px] font-medium text-emerald-800">
                    Berkas dipilih: {materialPdfFile.name}
                  </p>
                )}
              </div>
              <button
                type="submit"
                disabled={savingMaterial}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60"
              >
                {savingMaterial && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Simpan Materi Pekanan
              </button>
            </form>

            <div className="mt-5 space-y-2 border-t border-stone-100 pt-4">
              <p className="text-xs font-semibold text-stone-600">
                Daftar Materi Terdaftar ({materials.length})
              </p>
              <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                {materials.map((mat) => (
                  <div
                    key={mat.id}
                    className="rounded-xl border border-stone-200 bg-stone-50/60 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-stone-900">{mat.title}</span>
                      <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-800">
                        Pekan {mat.week_number ?? "-"} • {mat.grade_level}
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-stone-600">
                      {mat.key_objectives}
                    </p>
                    {mat.file_url && (
                      <div className="mt-2">
                        <a
                          href={resolveStorageUrl(mat.file_url) ?? "#"}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-800 transition hover:bg-emerald-50"
                        >
                          <FileText className="h-3.5 w-3.5" />
                          Lihat Lampiran PDF
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center gap-2.5">
              <CalendarCheck2 className="h-5 w-5 text-emerald-700" />
              <h2 className="text-base font-bold text-stone-900">
                Rekap Kehadiran Mentor &amp; Status Laporan
              </h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2.5 pr-2 font-semibold">Pekan</th>
                    <th className="py-2.5 pr-2 font-semibold">Mentor</th>
                    <th className="py-2.5 pr-2 font-semibold">Kelompok</th>
                    <th className="py-2.5 pr-2 font-semibold">Kehadiran</th>
                    <th className="py-2.5 font-semibold">Status Laporan</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {attendance.map((row) => (
                    <tr key={row.session_id} className="hover:bg-stone-50/50">
                      <td className="py-3 pr-2 font-semibold text-stone-800">
                        Pekan {row.week_number}
                      </td>
                      <td className="py-3 pr-2 text-stone-700">{row.mentor_name}</td>
                      <td className="py-3 pr-2 text-stone-600">
                        <div className="font-medium text-stone-800">{row.group_name}</div>
                        <div className="text-[11px] text-stone-400">{row.location_note || "-"}</div>
                      </td>
                      <td className="py-3 pr-2">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            row.mentor_present
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-rose-100 text-rose-700"
                          }`}
                        >
                          {row.mentor_present ? "Hadir" : "Berhalangan"}
                        </span>
                      </td>
                      <td className="py-3">
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                            row.report_status === "not_submitted"
                              ? "border-stone-200 bg-stone-100 text-stone-600"
                              : getJobStatusBadgeClass(row.report_status)
                          }`}
                        >
                          {row.report_status === "not_submitted"
                            ? "Belum dikirim"
                            : getJobStatusLabel(row.report_status)}
                        </span>
                      </td>
                    </tr>
                  ))}
                  {attendance.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-8 text-center text-stone-400">
                        Belum ada catatan kehadiran sesi mentor.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
