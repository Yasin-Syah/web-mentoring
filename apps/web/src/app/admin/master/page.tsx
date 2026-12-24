"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Calendar,
  CheckCircle2,
  Eye,
  EyeOff,
  GraduationCap,
  Layers,
  Loader2,
  Pencil,
  Plus,
  Search,
  Trash2,
  UserCheck,
  UserMinus,
  Users,
  X,
} from "lucide-react";
import {
  AcademicWeek,
  AdminMentor,
  AdminStudent,
  MentoringGroup,
  createAdminGroup,
  createAdminMentor,
  createAdminStudent,
  createAdminWeek,
  deleteAdminGroup,
  fetchAdminGroups,
  fetchAdminMentors,
  fetchAdminStudents,
  fetchWeeks,
  updateAdminGroup,
  updateAdminMentor,
  updateAdminStudent,
} from "@/lib/api";
import { AdminHeader } from "@/components/AdminHeader";
import { useAuth } from "@/lib/auth";
import { getInstitutionTerms } from "@/lib/uiLabels";

type MasterTab = "students" | "groups" | "mentors" | "weeks";

const GRADE_PRESETS = [
  "SD-1",
  "SD-2",
  "SD-3",
  "SD-4",
  "SD-5",
  "SD-6",
  "SMP-7",
  "SMP-8",
  "SMP-9",
  "SMA-10",
  "SMA-11",
  "SMA-12",
];

const CAMPUS_GRADE_PRESETS = ["FT-2025", "FEB-2025", "FMIPA-2025", "FKIP-2025", "UMUM"];

export default function AdminMasterDataPage() {
  const { user, activeInstitution, isLoading, logout } = useAuth();
  const router = useRouter();
  const terms = getInstitutionTerms(activeInstitution?.type);

  const [activeTab, setActiveTab] = useState<MasterTab>("students");
  const [students, setStudents] = useState<AdminStudent[]>([]);
  const [groups, setGroups] = useState<MentoringGroup[]>([]);
  const [mentors, setMentors] = useState<AdminMentor[]>([]);
  const [weeks, setWeeks] = useState<AcademicWeek[]>([]);

  // Form pekan akademik baru
  const [showWeekForm, setShowWeekForm] = useState(false);
  const [weekAcademicYear, setWeekAcademicYear] = useState("2026/2027-Ganjil");
  const [weekNumber, setWeekNumber] = useState(5);
  const [weekStartDate, setWeekStartDate] = useState("2026-08-17");
  const [weekEndDate, setWeekEndDate] = useState("2026-08-23");

  const [loadingData, setLoadingData] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Filter daftar siswa
  const [studentSearch, setStudentSearch] = useState("");
  const [filterGroupId, setFilterGroupId] = useState("");
  const [showInactiveStudents, setShowInactiveStudents] = useState(false);

  // Form siswa (tambah / ubah)
  const [showStudentForm, setShowStudentForm] = useState(false);
  const [editingStudentId, setEditingStudentId] = useState<string | null>(null);
  const [studentName, setStudentName] = useState("");
  const [studentNis, setStudentNis] = useState("");
  const [studentAliases, setStudentAliases] = useState("");
  const [studentGroupId, setStudentGroupId] = useState("");
  const [studentAccountEmail, setStudentAccountEmail] = useState("");
  const [studentAccountPassword, setStudentAccountPassword] = useState("");

  // Form kelompok (tambah / ubah)
  const [showGroupForm, setShowGroupForm] = useState(false);
  const [editingGroupId, setEditingGroupId] = useState<string | null>(null);
  const [groupName, setGroupName] = useState("");
  const [groupGradeLevel, setGroupGradeLevel] = useState("SD-5");
  const [groupAcademicYear, setGroupAcademicYear] = useState("2026/2027-Ganjil");
  const [groupMentorId, setGroupMentorId] = useState("");

  // Form mentor (tambah / ubah)
  const [showMentorForm, setShowMentorForm] = useState(false);
  const [editingMentorId, setEditingMentorId] = useState<string | null>(null);
  const [mentorName, setMentorName] = useState("");
  const [mentorEmail, setMentorEmail] = useState("");
  const [mentorPassword, setMentorPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const reloadMasterData = useCallback(async () => {
    const [mRes, gRes, sRes, wRes] = await Promise.all([
      fetchAdminMentors(),
      fetchAdminGroups(),
      fetchAdminStudents({ include_inactive: true }),
      fetchWeeks(),
    ]);
    setMentors(mRes);
    setGroups(gRes);
    setStudents(sRes);
    setWeeks(wRes);
    if (wRes.length > 0) {
      const maxWeek = Math.max(...wRes.map((w) => w.week_number));
      setWeekNumber(maxWeek + 1);
      setWeekAcademicYear(wRes[0].academic_year);
    }
  }, []);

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

    const init = async () => {
      setLoadingData(true);
      try {
        await reloadMasterData();
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Gagal memuat data instansi");
      } finally {
        setLoadingData(false);
      }
    };
    init();
  }, [user, activeInstitution, isLoading, router, reloadMasterData]);

  const activeStudentsCount = useMemo(
    () => students.filter((s) => s.is_active).length,
    [students],
  );
  const activeMentorsCount = useMemo(
    () => mentors.filter((m) => m.is_active).length,
    [mentors],
  );
  const activeMentors = useMemo(
    () => mentors.filter((m) => m.is_active),
    [mentors],
  );

  const filteredStudents = useMemo(() => {
    const q = studentSearch.trim().toLowerCase();
    return students.filter((s) => {
      if (!showInactiveStudents && !s.is_active) return false;
      if (filterGroupId === "unassigned" && s.group_id !== null) return false;
      if (filterGroupId && filterGroupId !== "unassigned" && s.group_id !== filterGroupId) {
        return false;
      }
      if (!q) return true;
      const aliasText = s.aliases.join(" ").toLowerCase();
      return (
        s.full_name.toLowerCase().includes(q) ||
        s.nis.toLowerCase().includes(q) ||
        aliasText.includes(q)
      );
    });
  }, [students, studentSearch, filterGroupId, showInactiveStudents]);

  const clearFeedback = () => {
    setErrorMsg(null);
    setSuccessMsg(null);
  };

  // --- Handlers Siswa ---
  const openCreateStudent = () => {
    clearFeedback();
    setEditingStudentId(null);
    setStudentName("");
    setStudentNis("");
    setStudentAliases("");
    setStudentGroupId(groups[0]?.id ?? "");
    setStudentAccountEmail("");
    setStudentAccountPassword("");
    setShowStudentForm(true);
  };

  const openEditStudent = (student: AdminStudent) => {
    clearFeedback();
    setEditingStudentId(student.id);
    setStudentName(student.full_name);
    setStudentNis(student.nis);
    setStudentAliases(student.aliases.join(", "));
    setStudentGroupId(student.group_id ?? "");
    setStudentAccountEmail(student.guardian_email ?? "");
    setStudentAccountPassword("");
    setShowStudentForm(true);
  };

  const closeStudentForm = () => {
    setShowStudentForm(false);
    setEditingStudentId(null);
  };

  const handleSubmitStudent = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    setSaving(true);
    const parsedAliases = studentAliases
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);

    try {
      if (editingStudentId) {
        await updateAdminStudent(editingStudentId, {
          nis: studentNis.trim(),
          full_name: studentName.trim(),
          aliases: parsedAliases,
          group_id: studentGroupId || undefined,
          clear_group: !studentGroupId,
          account_email: studentAccountEmail.trim() || undefined,
          account_password: studentAccountPassword.trim() || undefined,
        });
        setSuccessMsg(`Data siswa "${studentName.trim()}" berhasil diperbarui.`);
      } else {
        await createAdminStudent({
          nis: studentNis.trim(),
          full_name: studentName.trim(),
          aliases: parsedAliases,
          group_id: studentGroupId || null,
          is_active: true,
          account_email: studentAccountEmail.trim() || undefined,
          account_password: studentAccountPassword.trim() || undefined,
        });
        setSuccessMsg(`Siswa baru "${studentName.trim()}" berhasil ditambahkan.`);
      }
      await reloadMasterData();
      closeStudentForm();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan data siswa");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleStudentActive = async (student: AdminStudent) => {
    clearFeedback();
    setSaving(true);
    try {
      const nextState = !student.is_active;
      await updateAdminStudent(student.id, { is_active: nextState });
      await reloadMasterData();
      setSuccessMsg(
        nextState
          ? `Siswa "${student.full_name}" diaktifkan kembali.`
          : `Siswa "${student.full_name}" dinonaktifkan.`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengubah status siswa");
    } finally {
      setSaving(false);
    }
  };

  // --- Handlers Kelompok ---
  const openCreateGroup = () => {
    clearFeedback();
    setEditingGroupId(null);
    setGroupName("");
    setGroupGradeLevel(activeInstitution?.type === "kampus" ? "FT-2025" : "SD-5");
    setGroupAcademicYear("2026/2027-Ganjil");
    setGroupMentorId(activeMentors[0]?.id ?? "");
    setShowGroupForm(true);
  };

  const openEditGroup = (group: MentoringGroup) => {
    clearFeedback();
    setEditingGroupId(group.id);
    setGroupName(group.name);
    setGroupGradeLevel(group.grade_level);
    setGroupAcademicYear(group.academic_year);
    setGroupMentorId(group.mentor_id ?? "");
    setShowGroupForm(true);
  };

  const closeGroupForm = () => {
    setShowGroupForm(false);
    setEditingGroupId(null);
  };

  const handleSubmitGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    setSaving(true);
    try {
      if (editingGroupId) {
        await updateAdminGroup(editingGroupId, {
          name: groupName.trim(),
          grade_level: groupGradeLevel.trim(),
          academic_year: groupAcademicYear.trim(),
          mentor_id: groupMentorId || undefined,
          clear_mentor: !groupMentorId,
        });
        setSuccessMsg(`Kelompok "${groupName.trim()}" berhasil diperbarui.`);
      } else {
        await createAdminGroup({
          name: groupName.trim(),
          grade_level: groupGradeLevel.trim(),
          academic_year: groupAcademicYear.trim(),
          mentor_id: groupMentorId || null,
        });
        setSuccessMsg(`Kelompok baru "${groupName.trim()}" berhasil ditambahkan.`);
      }
      await reloadMasterData();
      closeGroupForm();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan data kelompok");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteGroup = async (group: MentoringGroup) => {
    clearFeedback();
    const confirmed = window.confirm(
      `Hapus kelompok "${group.name}"? Kelompok hanya bisa dihapus jika sudah kosong dari siswa dan riwayat sesi.`,
    );
    if (!confirmed) return;

    setSaving(true);
    try {
      await deleteAdminGroup(group.id);
      await reloadMasterData();
      setSuccessMsg(`Kelompok "${group.name}" berhasil dihapus.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menghapus kelompok");
    } finally {
      setSaving(false);
    }
  };

  // --- Handlers Mentor ---
  const openCreateMentor = () => {
    clearFeedback();
    setEditingMentorId(null);
    setMentorName("");
    setMentorEmail("");
    setMentorPassword("");
    setShowPassword(false);
    setShowMentorForm(true);
  };

  const openEditMentor = (mentor: AdminMentor) => {
    clearFeedback();
    setEditingMentorId(mentor.id);
    setMentorName(mentor.full_name);
    setMentorEmail(mentor.email);
    setMentorPassword("");
    setShowPassword(false);
    setShowMentorForm(true);
  };

  const closeMentorForm = () => {
    setShowMentorForm(false);
    setEditingMentorId(null);
    setMentorPassword("");
  };

  const handleSubmitMentor = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    setSaving(true);
    try {
      if (editingMentorId) {
        await updateAdminMentor(editingMentorId, {
          full_name: mentorName.trim(),
          email: mentorEmail.trim(),
          ...(mentorPassword.trim() ? { password: mentorPassword } : {}),
        });
        setSuccessMsg(`Data mentor "${mentorName.trim()}" berhasil diperbarui.`);
      } else {
        await createAdminMentor({
          full_name: mentorName.trim(),
          email: mentorEmail.trim(),
          password: mentorPassword,
        });
        setSuccessMsg(`Akun mentor "${mentorName.trim()}" berhasil dibuat dan siap digunakan.`);
      }
      await reloadMasterData();
      closeMentorForm();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan data mentor");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleMentorActive = async (mentor: AdminMentor) => {
    clearFeedback();
    setSaving(true);
    try {
      const nextState = !mentor.is_active;
      await updateAdminMentor(mentor.id, { is_active: nextState });
      await reloadMasterData();
      setSuccessMsg(
        nextState
          ? `Akun mentor "${mentor.full_name}" diaktifkan kembali.`
          : `Akun mentor "${mentor.full_name}" dinonaktifkan.`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengubah status mentor");
    } finally {
      setSaving(false);
    }
  };

  const handleCreateWeek = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    setSaving(true);
    try {
      const created = await createAdminWeek({
        academic_year: weekAcademicYear.trim(),
        week_number: Number(weekNumber),
        start_date: weekStartDate,
        end_date: weekEndDate,
      });
      await reloadMasterData();
      setShowWeekForm(false);
      setSuccessMsg(`Pekan ${created.week_number} (${created.academic_year}) berhasil ditambahkan.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menambahkan pekan mentoring");
    } finally {
      setSaving(false);
    }
  };

  if (isLoading || loadingData) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5]">
        <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white px-5 py-3.5 shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-medium text-stone-700">Memuat data sekolah...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#FAF8F5] pb-16">
      <AdminHeader userName={user?.full_name} onLogout={logout} />

      <main className="mx-auto max-w-6xl space-y-6 px-4 pt-6 sm:px-6">
        {/* Judul & Ringkasan */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-lg font-bold text-stone-900">
                Pengaturan Data {terms.institutionWord}
              </h2>
              <p className="mt-0.5 text-xs text-stone-600">
                Kelola daftar {terms.participantPlural.toLowerCase()}, pembagian{" "}
                {terms.groupLabel.toLowerCase()}, akun mentor pembina, dan jadwal pekan secara langsung.
              </p>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="flex items-center gap-3 rounded-xl border border-stone-200 bg-stone-50/70 p-3.5">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
                <GraduationCap className="h-5 w-5" />
              </div>
              <div>
                <p className="text-xs font-medium text-stone-500">{terms.participant} Aktif</p>
                <p className="text-xl font-bold text-stone-900">{activeStudentsCount}</p>
              </div>
            </div>
            <div className="flex items-center gap-3 rounded-xl border border-stone-200 bg-stone-50/70 p-3.5">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
                <Layers className="h-5 w-5" />
              </div>
              <div>
                <p className="text-xs font-medium text-stone-500">{terms.groupLabel}</p>
                <p className="text-xl font-bold text-stone-900">{groups.length}</p>
              </div>
            </div>
            <div className="flex items-center gap-3 rounded-xl border border-stone-200 bg-stone-50/70 p-3.5">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
                <Users className="h-5 w-5" />
              </div>
              <div>
                <p className="text-xs font-medium text-stone-500">Mentor Aktif</p>
                <p className="text-xl font-bold text-stone-900">{activeMentorsCount}</p>
              </div>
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

        {/* Sub-navigasi tab */}
        <div className="flex flex-wrap gap-2 rounded-2xl border border-stone-200 bg-white p-1.5 shadow-sm sm:inline-flex">
          <button
            type="button"
            onClick={() => {
              clearFeedback();
              setActiveTab("students");
            }}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition sm:flex-initial sm:text-sm ${
              activeTab === "students"
                ? "bg-emerald-800 text-white shadow-sm"
                : "text-stone-600 hover:bg-stone-100 hover:text-stone-900"
            }`}
          >
            <GraduationCap className="h-4 w-4" />
            Daftar {terms.participant}
          </button>
          <button
            type="button"
            onClick={() => {
              clearFeedback();
              setActiveTab("groups");
            }}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition sm:flex-initial sm:text-sm ${
              activeTab === "groups"
                ? "bg-emerald-800 text-white shadow-sm"
                : "text-stone-600 hover:bg-stone-100 hover:text-stone-900"
            }`}
          >
            <Layers className="h-4 w-4" />
            {terms.groupLabel}
          </button>
          <button
            type="button"
            onClick={() => {
              clearFeedback();
              setActiveTab("mentors");
            }}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition sm:flex-initial sm:text-sm ${
              activeTab === "mentors"
                ? "bg-emerald-800 text-white shadow-sm"
                : "text-stone-600 hover:bg-stone-100 hover:text-stone-900"
            }`}
          >
            <Users className="h-4 w-4" />
            Daftar Mentor
          </button>
          <button
            type="button"
            onClick={() => {
              clearFeedback();
              setActiveTab("weeks");
            }}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition sm:flex-initial sm:text-sm ${
              activeTab === "weeks"
                ? "bg-emerald-800 text-white shadow-sm"
                : "text-stone-600 hover:bg-stone-100 hover:text-stone-900"
            }`}
          >
            <Calendar className="h-4 w-4" />
            Jadwal Pekan
          </button>
        </div>

        {/* TAB 1: DAFTAR SISWA */}
        {activeTab === "students" && (
          <section className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-base font-bold text-stone-900">Daftar Siswa Mentoring</h3>
                <p className="text-xs text-stone-500">
                  Atur kelas/kelompok dan nama panggilan siswa agar mudah dikenali saat laporan suara.
                </p>
              </div>
              <button
                type="button"
                onClick={openCreateStudent}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900"
              >
                <Plus className="h-4 w-4" />
                Tambah Siswa
              </button>
            </div>

            {showStudentForm && (
              <form
                onSubmit={handleSubmitStudent}
                className="space-y-4 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4"
              >
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-bold text-stone-900">
                    {editingStudentId ? "Ubah Data Siswa" : "Tambah Siswa Baru"}
                  </h4>
                  <button
                    type="button"
                    onClick={closeStudentForm}
                    className="rounded-lg p-1 text-stone-500 hover:bg-stone-200/70"
                    aria-label="Tutup form siswa"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Nama Lengkap Siswa
                    </label>
                    <input
                      type="text"
                      required
                      value={studentName}
                      onChange={(e) => setStudentName(e.target.value)}
                      placeholder="Contoh: Muhammad Farhan Pratama"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Nomor Induk Siswa (NIS)
                    </label>
                    <input
                      type="text"
                      required
                      value={studentNis}
                      onChange={(e) => setStudentNis(e.target.value)}
                      placeholder="Contoh: SAP-2026-506"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Kelompok / Kelas
                    </label>
                    <select
                      value={studentGroupId}
                      onChange={(e) => setStudentGroupId(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    >
                      <option value="">Belum masuk kelompok</option>
                      {groups.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.name} ({g.grade_level})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Nama Panggilan (opsional)
                    </label>
                    <input
                      type="text"
                      value={studentAliases}
                      onChange={(e) => setStudentAliases(e.target.value)}
                      placeholder="Contoh: Farhan, Aan"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                    <p className="mt-1 text-[11px] text-stone-500">
                      Pisahkan dengan koma, mis. Farhan, Aan — membantu sistem mengenali nama saat mentor merekam laporan suara.
                    </p>
                  </div>
                </div>

                <div className="rounded-xl border border-stone-200 bg-white/90 p-3.5">
                  <p className="text-xs font-bold text-stone-800">
                    Akun Login Siswa / Wali (Mutaba&apos;ah Web) — Opsional
                  </p>
                  <p className="mt-0.5 text-[11px] text-stone-500">
                    Isi jika siswa atau wali akan login sendiri untuk mengisi mutaba&apos;ah harian di web.
                  </p>
                  <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Email Akun Siswa / Wali
                      </label>
                      <input
                        type="email"
                        value={studentAccountEmail}
                        onChange={(e) => setStudentAccountEmail(e.target.value)}
                        placeholder="siswa@sekolah.sch.id"
                        className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm text-stone-900 outline-none focus:border-emerald-700"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-stone-700">
                        Kata Sandi {editingStudentId ? "(kosongkan jika tidak diubah)" : "(min. 6 karakter)"}
                      </label>
                      <input
                        type="text"
                        value={studentAccountPassword}
                        onChange={(e) => setStudentAccountPassword(e.target.value)}
                        placeholder={editingStudentId ? "Biarkan kosong jika tetap" : "Minimal 6 karakter"}
                        className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm text-stone-900 outline-none focus:border-emerald-700"
                      />
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={closeStudentForm}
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
                    {editingStudentId ? "Simpan Perubahan" : "Simpan Siswa"}
                  </button>
                </div>
              </form>
            )}

            {/* Filter & Pencarian */}
            <div className="grid grid-cols-1 gap-3 border-t border-stone-100 pt-4 sm:grid-cols-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-stone-400" />
                <input
                  type="text"
                  value={studentSearch}
                  onChange={(e) => setStudentSearch(e.target.value)}
                  placeholder="Cari nama, NIS, atau panggilan..."
                  className="w-full rounded-xl border border-stone-200 bg-stone-50/70 py-2.5 pl-9 pr-3.5 text-xs text-stone-800 outline-none focus:border-emerald-700 focus:bg-white"
                />
              </div>
              <select
                value={filterGroupId}
                onChange={(e) => setFilterGroupId(e.target.value)}
                className="w-full rounded-xl border border-stone-200 bg-stone-50/70 px-3.5 py-2.5 text-xs text-stone-800 outline-none focus:border-emerald-700 focus:bg-white"
              >
                <option value="">Semua Kelompok</option>
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} ({g.grade_level})
                  </option>
                ))}
                <option value="unassigned">Belum Masuk Kelompok</option>
              </select>
              <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-stone-200 bg-stone-50/70 px-3.5 py-2.5 text-xs font-medium text-stone-700">
                <input
                  type="checkbox"
                  checked={showInactiveStudents}
                  onChange={(e) => setShowInactiveStudents(e.target.checked)}
                  className="h-4 w-4 rounded border-stone-300 text-emerald-700 focus:ring-emerald-700"
                />
                Tampilkan siswa nonaktif
              </label>
            </div>

            {/* Tabel Desktop */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2.5 pr-3 font-semibold">Siswa</th>
                    <th className="py-2.5 pr-3 font-semibold">NIS</th>
                    <th className="py-2.5 pr-3 font-semibold">Nama Panggilan</th>
                    <th className="py-2.5 pr-3 font-semibold">Kelompok &amp; Jenjang</th>
                    <th className="py-2.5 pr-3 font-semibold">Status</th>
                    <th className="py-2.5 text-right font-semibold">Tindakan</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {filteredStudents.map((s) => (
                    <tr key={s.id} className="hover:bg-stone-50/60">
                      <td className="py-3 pr-3 font-semibold text-stone-900">
                        <div>{s.full_name}</div>
                        {s.guardian_email && (
                          <span className="mt-1 inline-flex rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-800 ring-1 ring-emerald-200">
                            Akun Web: {s.guardian_email}
                          </span>
                        )}
                      </td>
                      <td className="py-3 pr-3 font-mono text-[11px] text-stone-600">{s.nis}</td>
                      <td className="py-3 pr-3">
                        {s.aliases.length > 0 ? (
                          <div className="flex flex-wrap gap-1">
                            {s.aliases.map((alias) => (
                              <span
                                key={alias}
                                className="rounded-full bg-stone-100 px-2 py-0.5 text-[11px] font-medium text-stone-700"
                              >
                                {alias}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-stone-400">-</span>
                        )}
                      </td>
                      <td className="py-3 pr-3 text-stone-700">
                        {s.group_name ? (
                          <div>
                            <div className="font-medium text-stone-800">{s.group_name}</div>
                            <div className="text-[11px] text-stone-500">{s.grade_level}</div>
                          </div>
                        ) : (
                          <span className="text-amber-700">Belum masuk kelompok</span>
                        )}
                      </td>
                      <td className="py-3 pr-3">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            s.is_active
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-stone-200 text-stone-600"
                          }`}
                        >
                          {s.is_active ? "Aktif" : "Nonaktif"}
                        </span>
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => openEditStudent(s)}
                            className="inline-flex items-center gap-1 rounded-lg border border-stone-200 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-stone-700 hover:bg-stone-50"
                          >
                            <Pencil className="h-3 w-3" />
                            Ubah
                          </button>
                          <button
                            type="button"
                            disabled={saving}
                            onClick={() => handleToggleStudentActive(s)}
                            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition ${
                              s.is_active
                                ? "border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                                : "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                            }`}
                          >
                            {s.is_active ? (
                              <>
                                <UserMinus className="h-3 w-3" />
                                Nonaktifkan
                              </>
                            ) : (
                              <>
                                <UserCheck className="h-3 w-3" />
                                Aktifkan
                              </>
                            )}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {filteredStudents.length === 0 && (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-stone-400">
                        Tidak ada data siswa yang sesuai filter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {/* Kartu Mobile */}
            <div className="space-y-3 md:hidden">
              {filteredStudents.map((s) => (
                <div
                  key={s.id}
                  className="rounded-xl border border-stone-200 bg-stone-50/50 p-3.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-bold text-stone-900">{s.full_name}</p>
                      <p className="text-xs text-stone-500">{s.nis}</p>
                      {s.guardian_email && (
                        <span className="mt-1 inline-flex rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-800 ring-1 ring-emerald-200">
                          Akun Web: {s.guardian_email}
                        </span>
                      )}
                    </div>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        s.is_active
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-stone-200 text-stone-600"
                      }`}
                    >
                      {s.is_active ? "Aktif" : "Nonaktif"}
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-stone-700">
                    {s.group_name ? `${s.group_name} (${s.grade_level})` : "Belum masuk kelompok"}
                  </p>
                  {s.aliases.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {s.aliases.map((alias) => (
                        <span
                          key={alias}
                          className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-stone-700 ring-1 ring-stone-200"
                        >
                          {alias}
                        </span>
                      ))}
                    </div>
                  )}
                  <div className="mt-3 flex gap-2">
                    <button
                      type="button"
                      onClick={() => openEditStudent(s)}
                      className="inline-flex flex-1 items-center justify-center gap-1 rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-700"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      Ubah
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleToggleStudentActive(s)}
                      className={`inline-flex flex-1 items-center justify-center gap-1 rounded-xl border px-3 py-2 text-xs font-semibold ${
                        s.is_active
                          ? "border-rose-200 bg-rose-50 text-rose-700"
                          : "border-emerald-200 bg-emerald-50 text-emerald-800"
                      }`}
                    >
                      {s.is_active ? "Nonaktifkan" : "Aktifkan"}
                    </button>
                  </div>
                </div>
              ))}
              {filteredStudents.length === 0 && (
                <p className="py-6 text-center text-xs text-stone-400">
                  Tidak ada data siswa yang sesuai filter.
                </p>
              )}
            </div>
          </section>
        )}

        {/* TAB 2: KELAS & KELOMPOK */}
        {activeTab === "groups" && (
          <section className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-base font-bold text-stone-900">Kelas &amp; Kelompok Mentoring</h3>
                <p className="text-xs text-stone-500">
                  Tambahkan kelas baru dan pasangkan masing-masing kelompok dengan mentor pembina.
                </p>
              </div>
              <button
                type="button"
                onClick={openCreateGroup}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900"
              >
                <Plus className="h-4 w-4" />
                Tambah Kelompok
              </button>
            </div>

            {showGroupForm && (
              <form
                onSubmit={handleSubmitGroup}
                className="space-y-4 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4"
              >
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-bold text-stone-900">
                    {editingGroupId ? "Ubah Kelas / Kelompok" : "Tambah Kelas / Kelompok Baru"}
                  </h4>
                  <button
                    type="button"
                    onClick={closeGroupForm}
                    className="rounded-lg p-1 text-stone-500 hover:bg-stone-200/70"
                    aria-label="Tutup form kelompok"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Nama Kelompok
                    </label>
                    <input
                      type="text"
                      required
                      value={groupName}
                      onChange={(e) => setGroupName(e.target.value)}
                      placeholder="Contoh: Kelompok Saung Jati - Kelas 6 SD"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Jenjang / Kelas
                    </label>
                    <input
                      type="text"
                      list="grade-presets"
                      required
                      value={groupGradeLevel}
                      onChange={(e) => setGroupGradeLevel(e.target.value)}
                      placeholder="Contoh: SD-6 atau SMP-8"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                    <datalist id="grade-presets">
                      {(activeInstitution?.type === "kampus"
                        ? CAMPUS_GRADE_PRESETS
                        : GRADE_PRESETS
                      ).map((preset) => (
                        <option key={preset} value={preset} />
                      ))}
                    </datalist>
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Tahun Ajaran
                    </label>
                    <input
                      type="text"
                      required
                      value={groupAcademicYear}
                      onChange={(e) => setGroupAcademicYear(e.target.value)}
                      placeholder="2026/2027-Ganjil"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Mentor Pembina
                    </label>
                    <select
                      value={groupMentorId}
                      onChange={(e) => setGroupMentorId(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    >
                      <option value="">Belum ditentukan</option>
                      {activeMentors.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.full_name} ({m.email})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={closeGroupForm}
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
                    {editingGroupId ? "Simpan Perubahan" : "Simpan Kelompok"}
                  </button>
                </div>
              </form>
            )}

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {groups.map((g) => (
                <div
                  key={g.id}
                  className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-stone-50/50 p-4"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h4 className="text-sm font-bold text-stone-900">{g.name}</h4>
                        <p className="mt-0.5 text-xs text-stone-500">Tahun ajaran {g.academic_year}</p>
                      </div>
                      <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                        {g.grade_level}
                      </span>
                    </div>

                    <div className="mt-3 space-y-1 text-xs text-stone-700">
                      <p>
                        <span className="font-semibold text-stone-600">Mentor Pembina:</span>{" "}
                        {g.mentor_name || <span className="text-amber-700">Belum ditetapkan</span>}
                      </p>
                      <p>
                        <span className="font-semibold text-stone-600">Jumlah Siswa Aktif:</span>{" "}
                        {g.students.length} siswa
                      </p>
                    </div>
                  </div>

                  <div className="mt-4 flex items-center justify-end gap-2 border-t border-stone-200/70 pt-3">
                    <button
                      type="button"
                      onClick={() => openEditGroup(g)}
                      className="inline-flex items-center gap-1 rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-50"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      Ubah
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleDeleteGroup(g)}
                      className="inline-flex items-center gap-1 rounded-xl border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Hapus
                    </button>
                  </div>
                </div>
              ))}
              {groups.length === 0 && (
                <p className="col-span-full py-8 text-center text-xs text-stone-400">
                  Belum ada kelompok mentoring terdaftar.
                </p>
              )}
            </div>
          </section>
        )}

        {/* TAB 3: DAFTAR MENTOR */}
        {activeTab === "mentors" && (
          <section className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-base font-bold text-stone-900">Daftar Akun Mentor</h3>
                <p className="text-xs text-stone-500">
                  Buat akun masuk untuk mentor baru atau perbarui kata sandi dengan aman.
                </p>
              </div>
              <button
                type="button"
                onClick={openCreateMentor}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900"
              >
                <Plus className="h-4 w-4" />
                Tambah Mentor
              </button>
            </div>

            {showMentorForm && (
              <form
                onSubmit={handleSubmitMentor}
                className="space-y-4 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4"
              >
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-bold text-stone-900">
                    {editingMentorId ? "Ubah Akun Mentor" : "Tambah Mentor Baru"}
                  </h4>
                  <button
                    type="button"
                    onClick={closeMentorForm}
                    className="rounded-lg p-1 text-stone-500 hover:bg-stone-200/70"
                    aria-label="Tutup form mentor"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Nama Lengkap Mentor
                    </label>
                    <input
                      type="text"
                      required
                      value={mentorName}
                      onChange={(e) => setMentorName(e.target.value)}
                      placeholder="Contoh: Ustadz Yusuf Mansur"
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
                      value={mentorEmail}
                      onChange={(e) => setMentorEmail(e.target.value)}
                      placeholder="mentor@sekolahalampurwakarta.sch.id"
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
                        required={!editingMentorId}
                        minLength={6}
                        value={mentorPassword}
                        onChange={(e) => setMentorPassword(e.target.value)}
                        placeholder={editingMentorId ? "Opsional (min. 6 karakter)" : "Minimal 6 karakter"}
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
                    {editingMentorId && (
                      <p className="mt-1 text-[11px] text-stone-500">
                        Kosongkan jika tidak ingin mengganti kata sandi.
                      </p>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={closeMentorForm}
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
                    {editingMentorId ? "Simpan Perubahan" : "Buat Akun Mentor"}
                  </button>
                </div>
              </form>
            )}

            <div className="space-y-3">
              {mentors.map((m) => (
                <div
                  key={m.id}
                  className="flex flex-col gap-3 rounded-2xl border border-stone-200 bg-stone-50/50 p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="text-sm font-bold text-stone-900">{m.full_name}</h4>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          m.is_active
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-stone-200 text-stone-600"
                        }`}
                      >
                        {m.is_active ? "Aktif" : "Nonaktif"}
                      </span>
                    </div>
                    <p className="text-xs text-stone-600">{m.email}</p>
                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                      {m.group_names.length > 0 ? (
                        m.group_names.map((gName) => (
                          <span
                            key={gName}
                            className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-medium text-emerald-800 ring-1 ring-emerald-200"
                          >
                            {gName}
                          </span>
                        ))
                      ) : (
                        <span className="text-[11px] text-stone-400">Belum membina kelompok</span>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openEditMentor(m)}
                      className="inline-flex items-center gap-1 rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      Ubah
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleToggleMentorActive(m)}
                      className={`inline-flex items-center gap-1 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                        m.is_active
                          ? "border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                          : "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                      }`}
                    >
                      {m.is_active ? (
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
              {mentors.length === 0 && (
                <p className="py-8 text-center text-xs text-stone-400">
                  Belum ada akun mentor terdaftar.
                </p>
              )}
            </div>
          </section>
        )}

        {/* TAB 4: JADWAL PEKAN */}
        {activeTab === "weeks" && (
          <section className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-base font-bold text-stone-900">Jadwal Pekan Mentoring</h3>
                <p className="text-xs text-stone-500">
                  Tambahkan pekan mentoring baru sesuai kalender akademik {terms.institutionWord.toLowerCase()}.
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  clearFeedback();
                  setShowWeekForm((prev) => !prev);
                }}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900"
              >
                <Plus className="h-4 w-4" />
                Tambah Pekan
              </button>
            </div>

            {showWeekForm && (
              <form
                onSubmit={handleCreateWeek}
                className="space-y-4 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4"
              >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Tahun Ajaran / Semester
                    </label>
                    <input
                      type="text"
                      required
                      value={weekAcademicYear}
                      onChange={(e) => setWeekAcademicYear(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Nomor Pekan
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={53}
                      required
                      value={weekNumber}
                      onChange={(e) => setWeekNumber(Number(e.target.value))}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Tanggal Mulai
                    </label>
                    <input
                      type="date"
                      required
                      value={weekStartDate}
                      onChange={(e) => setWeekStartDate(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Tanggal Selesai
                    </label>
                    <input
                      type="date"
                      required
                      value={weekEndDate}
                      onChange={(e) => setWeekEndDate(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    />
                  </div>
                </div>
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowWeekForm(false)}
                    className="rounded-xl border border-stone-200 bg-white px-4 py-2 text-xs font-semibold text-stone-700"
                  >
                    Batal
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-800 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-emerald-900 disabled:opacity-60"
                  >
                    {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    Simpan Pekan
                  </button>
                </div>
              </form>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {weeks.map((wk) => (
                <div
                  key={wk.id}
                  className="rounded-xl border border-stone-200 bg-stone-50/50 p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold text-stone-900">Pekan {wk.week_number}</span>
                    <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                      {wk.academic_year}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-stone-600">
                    {wk.start_date} s.d. {wk.end_date}
                  </p>
                </div>
              ))}
              {weeks.length === 0 && (
                <p className="col-span-full py-6 text-center text-xs text-stone-400">
                  Belum ada jadwal pekan mentoring.
                </p>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
