"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Eye,
  EyeOff,
  GraduationCap,
  Layers,
  Loader2,
  LogOut,
  Pencil,
  Plus,
  School,
  ShieldCheck,
  UserCheck,
  UserMinus,
  Users,
  X,
} from "lucide-react";
import {
  InstitutionSummary,
  InstitutionType,
  MasterAdminUser,
  MasterOverviewResponse,
  createMasterAdmin,
  createMasterInstitution,
  fetchMasterAdmins,
  fetchMasterOverview,
  updateMasterAdmin,
  updateMasterInstitution,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { getInstitutionTypeLabel } from "@/lib/uiLabels";

type MasterPageTab = "institutions" | "admins";

const INSTITUTION_TYPE_OPTIONS: Array<{ value: InstitutionType; label: string }> = [
  { value: "sd", label: "SD / Madrasah Ibtidaiyah" },
  { value: "smp", label: "SMP / Madrasah Tsanawiyah" },
  { value: "sma", label: "SMA / SMK / Aliyah" },
  { value: "sekolah_terpadu", label: "Sekolah Terpadu (SD–SMA)" },
  { value: "kampus", label: "Kampus / Perguruan Tinggi" },
  { value: "umum", label: "Lembaga / Komunitas Pembinaan" },
];

export default function MasterDashboardPage() {
  const { user, isLoading, logout, selectInstitution } = useAuth();
  const router = useRouter();

  const [activeTab, setActiveTab] = useState<MasterPageTab>("institutions");
  const [overview, setOverview] = useState<MasterOverviewResponse | null>(null);
  const [admins, setAdmins] = useState<MasterAdminUser[]>([]);
  const [loadingData, setLoadingData] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Form Instansi (Sekolah / Kampus)
  const [showInstForm, setShowInstForm] = useState(false);
  const [editingInstId, setEditingInstId] = useState<string | null>(null);
  const [instName, setInstName] = useState("");
  const [instCode, setInstCode] = useState("");
  const [instType, setInstType] = useState<InstitutionType>("sekolah_terpadu");
  const [instCity, setInstCity] = useState("");
  const [instYear, setInstYear] = useState("2026/2027-Ganjil");

  // Filter & Form Admin Instansi
  const [filterAdminInstId, setFilterAdminInstId] = useState("");
  const [showAdminForm, setShowAdminForm] = useState(false);
  const [editingAdminId, setEditingAdminId] = useState<string | null>(null);
  const [adminInstId, setAdminInstId] = useState("");
  const [adminName, setAdminName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPassword, setAdminPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const reloadAll = useCallback(async () => {
    const [ov, admList] = await Promise.all([fetchMasterOverview(), fetchMasterAdmins()]);
    setOverview(ov);
    setAdmins(admList);
  }, []);

  useEffect(() => {
    if (isLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    if (user.role === "admin_sekolah") {
      router.replace("/admin");
      return;
    }
    if (user.role !== "master_admin") {
      router.replace("/mentor/sesi/44444444-4444-4444-8444-444444444401");
      return;
    }

    setLoadingData(true);
    reloadAll()
      .catch((err) => {
        setErrorMsg(err instanceof Error ? err.message : "Gagal memuat data pusat");
      })
      .finally(() => setLoadingData(false));
  }, [isLoading, user, router, reloadAll]);

  const institutions = useMemo(() => overview?.institutions ?? [], [overview]);

  const filteredAdmins = useMemo(() => {
    if (!filterAdminInstId) return admins;
    return admins.filter((a) => a.institution_id === filterAdminInstId);
  }, [admins, filterAdminInstId]);

  const clearFeedback = () => {
    setErrorMsg(null);
    setSuccessMsg(null);
  };

  // --- Instansi Handlers ---
  const openCreateInst = () => {
    clearFeedback();
    setEditingInstId(null);
    setInstName("");
    setInstCode("");
    setInstType("sekolah_terpadu");
    setInstCity("");
    setInstYear("2026/2027-Ganjil");
    setShowInstForm(true);
  };

  const openEditInst = (inst: InstitutionSummary) => {
    clearFeedback();
    setEditingInstId(inst.id);
    setInstName(inst.name);
    setInstCode(inst.code);
    setInstType((inst.type as InstitutionType) || "sekolah_terpadu");
    setInstCity(inst.city ?? "");
    setShowInstForm(true);
  };

  const closeInstForm = () => {
    setShowInstForm(false);
    setEditingInstId(null);
  };

  const handleSubmitInst = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    setSaving(true);
    try {
      if (editingInstId) {
        await updateMasterInstitution(editingInstId, {
          name: instName.trim(),
          code: instCode.trim(),
          type: instType,
          city: instCity.trim() || null,
        });
        setSuccessMsg(`Data instansi "${instName.trim()}" berhasil diperbarui.`);
      } else {
        await createMasterInstitution({
          name: instName.trim(),
          code: instCode.trim(),
          type: instType,
          city: instCity.trim() || null,
          academic_year: instYear.trim() || "2026/2027-Ganjil",
        });
        setSuccessMsg(
          `Instansi "${instName.trim()}" berhasil ditambahkan beserta jadwal 4 pekan awal.`,
        );
      }
      await reloadAll();
      closeInstForm();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan data instansi");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleInstActive = async (inst: InstitutionSummary) => {
    clearFeedback();
    setSaving(true);
    try {
      const nextState = !inst.is_active;
      await updateMasterInstitution(inst.id, { is_active: nextState });
      await reloadAll();
      setSuccessMsg(
        nextState
          ? `Instansi "${inst.name}" diaktifkan kembali.`
          : `Instansi "${inst.name}" dinonaktifkan sementara.`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengubah status instansi");
    } finally {
      setSaving(false);
    }
  };

  const handleEnterInstitution = (inst: InstitutionSummary) => {
    selectInstitution({
      id: inst.id,
      code: inst.code,
      name: inst.name,
      type: inst.type,
      city: inst.city ?? null,
    });
    router.push("/admin");
  };

  // --- Admin Instansi Handlers ---
  const openCreateAdmin = () => {
    clearFeedback();
    setEditingAdminId(null);
    setAdminInstId(institutions[0]?.id ?? "");
    setAdminName("");
    setAdminEmail("");
    setAdminPassword("");
    setShowPassword(false);
    setShowAdminForm(true);
  };

  const openEditAdmin = (adm: MasterAdminUser) => {
    clearFeedback();
    setEditingAdminId(adm.id);
    setAdminInstId(adm.institution_id ?? institutions[0]?.id ?? "");
    setAdminName(adm.full_name);
    setAdminEmail(adm.email);
    setAdminPassword("");
    setShowPassword(false);
    setShowAdminForm(true);
  };

  const closeAdminForm = () => {
    setShowAdminForm(false);
    setEditingAdminId(null);
    setAdminPassword("");
  };

  const handleSubmitAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    setSaving(true);
    try {
      if (editingAdminId) {
        await updateMasterAdmin(editingAdminId, {
          institution_id: adminInstId || undefined,
          full_name: adminName.trim(),
          email: adminEmail.trim(),
          ...(adminPassword.trim() ? { password: adminPassword } : {}),
        });
        setSuccessMsg(`Akun admin "${adminName.trim()}" berhasil diperbarui.`);
      } else {
        await createMasterAdmin({
          institution_id: adminInstId,
          full_name: adminName.trim(),
          email: adminEmail.trim(),
          password: adminPassword,
        });
        setSuccessMsg(`Akun admin "${adminName.trim()}" berhasil dibuat.`);
      }
      await reloadAll();
      closeAdminForm();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan akun admin instansi");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleAdminActive = async (adm: MasterAdminUser) => {
    clearFeedback();
    setSaving(true);
    try {
      const nextState = !adm.is_active;
      await updateMasterAdmin(adm.id, { is_active: nextState });
      await reloadAll();
      setSuccessMsg(
        nextState
          ? `Akun admin "${adm.full_name}" diaktifkan kembali.`
          : `Akun admin "${adm.full_name}" dinonaktifkan.`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengubah status akun admin");
    } finally {
      setSaving(false);
    }
  };

  if (isLoading || loadingData) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5]">
        <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white px-5 py-3.5 shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-medium text-stone-700">Memuat portal pusat...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#FAF8F5] pb-16">
      <header className="sticky top-0 z-30 border-b border-stone-200 bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-800 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold leading-tight text-stone-900 sm:text-lg">
                Portal Pusat Mentoring
              </h1>
              <p className="text-xs text-stone-500">
                Master Admin Lintas Sekolah &amp; Kampus
                {user?.full_name ? ` • ${user.full_name}` : ""}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={logout}
            className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3.5 py-2 text-xs font-semibold text-stone-700 transition hover:bg-stone-50"
          >
            <LogOut className="h-4 w-4" />
            Keluar
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 pt-6 sm:px-6">
        {/* 4 KPI Pusat */}
        <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
              <Building2 className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-stone-500">Instansi Aktif</p>
              <p className="text-2xl font-bold text-stone-900">
                {overview?.active_institutions ?? 0}
              </p>
              <p className="text-[11px] text-stone-500">
                {overview?.total_schools ?? 0} Sekolah • {overview?.total_campuses ?? 0} Kampus
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
              <Layers className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-stone-500">Total Kelompok / Halaqah</p>
              <p className="text-2xl font-bold text-stone-900">{overview?.total_groups ?? 0}</p>
              <p className="text-[11px] text-stone-500">Terdaftar di instansi aktif</p>
            </div>
          </div>

          <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
              <Users className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-stone-500">Total Mentor Aktif</p>
              <p className="text-2xl font-bold text-stone-900">{overview?.total_mentors ?? 0}</p>
              <p className="text-[11px] text-stone-500">
                {overview?.total_admins ?? 0} Admin instansi aktif
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
              <GraduationCap className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-medium text-stone-500">Total Peserta Aktif</p>
              <p className="text-2xl font-bold text-stone-900">{overview?.total_students ?? 0}</p>
              <p className="text-[11px] text-stone-500">Siswa &amp; mahasiswa terbina</p>
            </div>
          </div>
        </section>

        {successMsg && (
          <div className="flex items-start gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <span>{successMsg}</span>
          </div>
        )}
        {errorMsg && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
            {errorMsg}
          </div>
        )}

        {/* Navigasi Tab */}
        <div className="flex flex-wrap gap-2 rounded-2xl border border-stone-200 bg-white p-1.5 shadow-sm sm:inline-flex">
          <button
            type="button"
            onClick={() => {
              clearFeedback();
              setActiveTab("institutions");
            }}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition sm:flex-initial sm:text-sm ${
              activeTab === "institutions"
                ? "bg-emerald-800 text-white shadow-sm"
                : "text-stone-600 hover:bg-stone-100 hover:text-stone-900"
            }`}
          >
            <School className="h-4 w-4" />
            Daftar Sekolah &amp; Kampus
          </button>
          <button
            type="button"
            onClick={() => {
              clearFeedback();
              setActiveTab("admins");
            }}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition sm:flex-initial sm:text-sm ${
              activeTab === "admins"
                ? "bg-emerald-800 text-white shadow-sm"
                : "text-stone-600 hover:bg-stone-100 hover:text-stone-900"
            }`}
          >
            <ShieldCheck className="h-4 w-4" />
            Admin Instansi
          </button>
        </div>

        {/* TAB 1: DAFTAR SEKOLAH & KAMPUS */}
        {activeTab === "institutions" && (
          <section className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-base font-bold text-stone-900">
                  Sekolah &amp; Kampus Terdaftar
                </h2>
                <p className="text-xs text-stone-500">
                  Setiap instansi memiliki ruang data, jadwal pekan, materi, dan analitik tersendiri.
                </p>
              </div>
              <button
                type="button"
                onClick={openCreateInst}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900"
              >
                <Plus className="h-4 w-4" />
                Tambah Sekolah / Kampus
              </button>
            </div>

            {showInstForm && (
              <form
                onSubmit={handleSubmitInst}
                className="space-y-4 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-stone-900">
                    {editingInstId ? "Ubah Data Instansi" : "Tambah Sekolah atau Kampus Baru"}
                  </h3>
                  <button
                    type="button"
                    onClick={closeInstForm}
                    className="rounded-lg p-1 text-stone-500 hover:bg-stone-200/70"
                    aria-label="Tutup form instansi"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Nama Sekolah / Kampus
                    </label>
                    <input
                      type="text"
                      required
                      value={instName}
                      onChange={(e) => setInstName(e.target.value)}
                      placeholder="Contoh: LDK Salman ITB atau SDIT Al-Hikmah"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Kode Singkat (Unik)
                    </label>
                    <input
                      type="text"
                      required
                      value={instCode}
                      onChange={(e) => setInstCode(e.target.value)}
                      placeholder="Contoh: ITB-SALMAN atau SAP-PWK"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm uppercase text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Jenis Instansi
                    </label>
                    <select
                      value={instType}
                      onChange={(e) => setInstType(e.target.value as InstitutionType)}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    >
                      {INSTITUTION_TYPE_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Kota / Wilayah (opsional)
                    </label>
                    <input
                      type="text"
                      value={instCity}
                      onChange={(e) => setInstCity(e.target.value)}
                      placeholder="Contoh: Bandung, Purwakarta"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  {!editingInstId && (
                    <div className="sm:col-span-2">
                      <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                        Tahun Ajaran / Semester Awal
                      </label>
                      <input
                        type="text"
                        required
                        value={instYear}
                        onChange={(e) => setInstYear(e.target.value)}
                        placeholder="2026/2027-Ganjil"
                        className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700 sm:max-w-xs"
                      />
                      <p className="mt-1 text-[11px] text-stone-500">
                        Sistem otomatis membuatkan 4 pekan mentoring awal agar instansi langsung siap digunakan.
                      </p>
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={closeInstForm}
                    className="rounded-xl border border-stone-200 bg-white px-4 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
                  >
                    Batal
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-emerald-900 disabled:opacity-60"
                  >
                    {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    {editingInstId ? "Simpan Perubahan" : "Simpan Instansi"}
                  </button>
                </div>
              </form>
            )}

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {institutions.map((inst) => (
                <div
                  key={inst.id}
                  className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-stone-50/50 p-4"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-bold text-stone-900">{inst.name}</h3>
                          <span className="rounded-full bg-stone-200/80 px-2 py-0.5 font-mono text-[10px] font-semibold text-stone-700">
                            {inst.code}
                          </span>
                        </div>
                        <p className="mt-0.5 text-xs text-stone-500">
                          {getInstitutionTypeLabel(inst.type)}
                          {inst.city ? ` • ${inst.city}` : ""}
                        </p>
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          inst.is_active
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-stone-200 text-stone-600"
                        }`}
                      >
                        {inst.is_active ? "Aktif" : "Nonaktif"}
                      </span>
                    </div>

                    <div className="mt-3 grid grid-cols-4 gap-2 rounded-xl border border-stone-200/80 bg-white p-2.5 text-center">
                      <div>
                        <p className="text-[10px] text-stone-500">Admin</p>
                        <p className="text-sm font-bold text-stone-900">{inst.admin_count}</p>
                      </div>
                      <div>
                        <p className="text-[10px] text-stone-500">Mentor</p>
                        <p className="text-sm font-bold text-stone-900">{inst.mentor_count}</p>
                      </div>
                      <div>
                        <p className="text-[10px] text-stone-500">
                          {inst.type === "kampus" ? "Halaqah" : "Kelompok"}
                        </p>
                        <p className="text-sm font-bold text-stone-900">{inst.group_count}</p>
                      </div>
                      <div>
                        <p className="text-[10px] text-stone-500">
                          {inst.type === "kampus" ? "Mahasiswa" : "Siswa"}
                        </p>
                        <p className="text-sm font-bold text-stone-900">{inst.student_count}</p>
                      </div>
                    </div>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-stone-200/70 pt-3">
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => openEditInst(inst)}
                        className="inline-flex items-center gap-1 rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-50"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                        Ubah
                      </button>
                      <button
                        type="button"
                        disabled={saving}
                        onClick={() => handleToggleInstActive(inst)}
                        className={`inline-flex items-center gap-1 rounded-xl border px-3 py-1.5 text-xs font-semibold ${
                          inst.is_active
                            ? "border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                            : "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                        }`}
                      >
                        {inst.is_active ? "Nonaktifkan" : "Aktifkan"}
                      </button>
                    </div>

                    <button
                      type="button"
                      onClick={() => handleEnterInstitution(inst)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-800 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900"
                    >
                      Kelola Instansi
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
              {institutions.length === 0 && (
                <p className="col-span-full py-8 text-center text-xs text-stone-400">
                  Belum ada sekolah atau kampus terdaftar.
                </p>
              )}
            </div>
          </section>
        )}

        {/* TAB 2: ADMIN INSTANSI */}
        {activeTab === "admins" && (
          <section className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-base font-bold text-stone-900">Daftar Admin Instansi</h2>
                <p className="text-xs text-stone-500">
                  Buat atau kelola akun pengelola untuk masing-masing sekolah dan kampus.
                </p>
              </div>
              <button
                type="button"
                onClick={openCreateAdmin}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900"
              >
                <Plus className="h-4 w-4" />
                Tambah Admin Instansi
              </button>
            </div>

            {showAdminForm && (
              <form
                onSubmit={handleSubmitAdmin}
                className="space-y-4 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-stone-900">
                    {editingAdminId ? "Ubah Akun Admin Instansi" : "Tambah Admin Instansi Baru"}
                  </h3>
                  <button
                    type="button"
                    onClick={closeAdminForm}
                    className="rounded-lg p-1 text-stone-500 hover:bg-stone-200/70"
                    aria-label="Tutup form admin"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Sekolah / Kampus
                    </label>
                    <select
                      required
                      value={adminInstId}
                      onChange={(e) => setAdminInstId(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    >
                      {institutions.map((inst) => (
                        <option key={inst.id} value={inst.id}>
                          {inst.name} ({inst.code})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Nama Lengkap Admin
                    </label>
                    <input
                      type="text"
                      required
                      value={adminName}
                      onChange={(e) => setAdminName(e.target.value)}
                      placeholder="Contoh: Pengurus LDK Salman"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Email Masuk
                    </label>
                    <input
                      type="email"
                      required
                      value={adminEmail}
                      onChange={(e) => setAdminEmail(e.target.value)}
                      placeholder="admin@instansi.ac.id"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Kata Sandi
                    </label>
                    <div className="relative">
                      <input
                        type={showPassword ? "text" : "password"}
                        required={!editingAdminId}
                        minLength={6}
                        value={adminPassword}
                        onChange={(e) => setAdminPassword(e.target.value)}
                        placeholder={editingAdminId ? "Opsional (min. 6 karakter)" : "Minimal 6 karakter"}
                        className="w-full rounded-xl border border-stone-200 bg-white py-2.5 pl-3.5 pr-10 text-sm text-stone-900 outline-none focus:border-emerald-700"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((prev) => !prev)}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-stone-400 hover:text-stone-700"
                        aria-label={showPassword ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
                      >
                        {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    </div>
                    {editingAdminId && (
                      <p className="mt-1 text-[11px] text-stone-500">
                        Kosongkan jika tidak ingin mengganti kata sandi.
                      </p>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={closeAdminForm}
                    className="rounded-xl border border-stone-200 bg-white px-4 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
                  >
                    Batal
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-emerald-900 disabled:opacity-60"
                  >
                    {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    {editingAdminId ? "Simpan Perubahan" : "Buat Akun Admin"}
                  </button>
                </div>
              </form>
            )}

            <div className="border-t border-stone-100 pt-3">
              <select
                value={filterAdminInstId}
                onChange={(e) => setFilterAdminInstId(e.target.value)}
                className="w-full rounded-xl border border-stone-200 bg-stone-50/70 px-3.5 py-2.5 text-xs text-stone-800 outline-none focus:border-emerald-700 focus:bg-white sm:max-w-xs"
              >
                <option value="">Semua Sekolah &amp; Kampus</option>
                {institutions.map((inst) => (
                  <option key={inst.id} value={inst.id}>
                    {inst.name} ({inst.code})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-3">
              {filteredAdmins.map((adm) => (
                <div
                  key={adm.id}
                  className="flex flex-col gap-3 rounded-2xl border border-stone-200 bg-stone-50/50 p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-bold text-stone-900">{adm.full_name}</h3>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          adm.is_active
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-stone-200 text-stone-600"
                        }`}
                      >
                        {adm.is_active ? "Aktif" : "Nonaktif"}
                      </span>
                    </div>
                    <p className="text-xs text-stone-600">{adm.email}</p>
                    <p className="text-[11px] font-medium text-emerald-800">
                      {adm.institution_name || "Belum tertaut"}
                      {adm.institution_code ? ` (${adm.institution_code})` : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openEditAdmin(adm)}
                      className="inline-flex items-center gap-1 rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      Ubah
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleToggleAdminActive(adm)}
                      className={`inline-flex items-center gap-1 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                        adm.is_active
                          ? "border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                          : "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                      }`}
                    >
                      {adm.is_active ? (
                        <>
                          <UserMinus className="h-3.5 w-3.5" />
                          Nonaktifkan
                        </>
                      ) : (
                        <>
                          <UserCheck className="h-3.5 w-3.5" />
                          Aktifkan
                        </>
                      )}
                    </button>
                  </div>
                </div>
              ))}
              {filteredAdmins.length === 0 && (
                <p className="py-8 text-center text-xs text-stone-400">
                  Belum ada akun admin instansi sesuai filter.
                </p>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
