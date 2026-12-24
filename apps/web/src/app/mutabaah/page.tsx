"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  Circle,
  Leaf,
  Loader2,
  LogOut,
  Save,
  Sparkles,
} from "lucide-react";
import {
  MyMutabaahResponse,
  fetchMyMutabaah,
  saveMyDailyMutabaah,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { getJobStatusBadgeClass, getJobStatusLabel } from "@/lib/uiLabels";

const CATEGORY_META: Record<string, { title: string; order: number }> = {
  wajib: { title: "Shalat Wajib", order: 1 },
  sunnah: { title: "Shalat Sunnah", order: 2 },
  quran: { title: "Al-Qur'an", order: 3 },
  akhlak: { title: "Akhlak & Adab", order: 4 },
};

function getTodayDayIndex(): number {
  const jsDay = new Date().getDay(); // 0=Sun, 1=Mon, ..., 6=Sat
  return jsDay === 0 ? 7 : jsDay;
}

export default function StudentMutabaahPage() {
  const { user, isLoading, logout } = useAuth();
  const router = useRouter();

  const [data, setData] = useState<MyMutabaahResponse | null>(null);
  const [loadingPage, setLoadingPage] = useState(true);
  const [selectedStudentId, setSelectedStudentId] = useState<string>("");
  const [selectedWeekId, setSelectedWeekId] = useState<string>("");
  const [selectedDay, setSelectedDay] = useState<number>(getTodayDayIndex);
  const [cellStates, setCellStates] = useState<Record<string, "done" | "missed">>({});
  const [saving, setSaving] = useState(false);
  const [bannerMsg, setBannerMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadData = useCallback(async (weekId?: string, studentId?: string) => {
    setLoadingPage(true);
    setErrorMsg(null);
    try {
      const res = await fetchMyMutabaah({ week_id: weekId, student_id: studentId });
      setData(res);
      setSelectedStudentId(res.selected_student_id ?? "");
      setSelectedWeekId(res.selected_week?.id ?? "");
      const map: Record<string, "done" | "missed"> = {};
      for (const c of res.cells) {
        map[`${c.item_code}:${c.day_index}`] = c.final_status === "done" ? "done" : "missed";
      }
      setCellStates(map);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal memuat data mutaba'ah");
    } finally {
      setLoadingPage(false);
    }
  }, []);

  useEffect(() => {
    if (isLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    if (user.role !== "wali_siswa") {
      router.replace("/");
      return;
    }
    loadData();
  }, [isLoading, user, router, loadData]);

  const groupedItems = useMemo(() => {
    const items = data?.items ?? [];
    const groups: Record<string, typeof items> = {};
    for (const item of items) {
      const key = item.category || "lainnya";
      if (!groups[key]) groups[key] = [];
      groups[key].push(item);
    }
    return Object.entries(groups).sort((a, b) => {
      const orderA = CATEGORY_META[a[0]]?.order ?? 99;
      const orderB = CATEGORY_META[b[0]]?.order ?? 99;
      return orderA - orderB;
    });
  }, [data?.items]);

  const weeklyStats = useMemo(() => {
    const total = (data?.items.length ?? 0) * (data?.days.length ?? 7);
    if (total === 0) return { done: 0, total: 0, pct: 0 };
    let done = 0;
    for (const item of data?.items ?? []) {
      for (let d = 1; d <= (data?.days.length ?? 7); d++) {
        if (cellStates[`${item.code}:${d}`] === "done") done += 1;
      }
    }
    return { done, total, pct: Math.round((done / total) * 100) };
  }, [cellStates, data?.items, data?.days]);

  const getDayDoneCount = (dayIdx: number) => {
    let count = 0;
    for (const item of data?.items ?? []) {
      if (cellStates[`${item.code}:${dayIdx}`] === "done") count += 1;
    }
    return count;
  };

  const toggleItem = (itemCode: string) => {
    const key = `${itemCode}:${selectedDay}`;
    setCellStates((prev) => ({
      ...prev,
      [key]: prev[key] === "done" ? "missed" : "done",
    }));
  };

  const markAllToday = () => {
    if (!data) return;
    setCellStates((prev) => {
      const next = { ...prev };
      for (const item of data.items) {
        next[`${item.code}:${selectedDay}`] = "done";
      }
      return next;
    });
  };

  const handleSaveToday = async () => {
    if (!data || !selectedStudentId || !selectedWeekId) return;
    setSaving(true);
    setBannerMsg(null);
    setErrorMsg(null);
    try {
      const payloadItems = data.items.map((item) => ({
        item_code: item.code,
        status: cellStates[`${item.code}:${selectedDay}`] === "done" ? "done" as const : "missed" as const,
      }));
      const res = await saveMyDailyMutabaah({
        student_id: selectedStudentId,
        week_id: selectedWeekId,
        day_index: selectedDay,
        items: payloadItems,
      });
      setData((prev) =>
        prev
          ? {
              ...prev,
              submission_id: res.submission_id,
              submission_status: res.status,
            }
          : prev,
      );
      const dayName = data.days[selectedDay - 1] ?? `Hari ${selectedDay}`;
      setBannerMsg(
        `Alhamdulillah, mutaba'ah hari ${dayName} tersimpan (${res.done_count}/${res.total_items} terlaksana). Menunggu konfirmasi mentor.`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan mutaba'ah harian");
    } finally {
      setSaving(false);
    }
  };

  if (isLoading || loadingPage) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5]">
        <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white px-5 py-3.5 shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-medium text-stone-700">Memuat buku mutaba&apos;ah...</span>
        </div>
      </div>
    );
  }

  const activeStudent = data?.students.find((s) => s.id === selectedStudentId);
  const webEnabled = data?.institution.yaumiyah_mode === "web_daily" || data?.institution.yaumiyah_mode === "hybrid";

  return (
    <div className="min-h-screen bg-[#FAF8F5] pb-24">
      <header className="sticky top-0 z-30 border-b border-stone-200 bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-4 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-800 text-white shadow-sm">
              <Leaf className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-stone-900 sm:text-base">
                Mutaba&apos;ah Harian
              </h1>
              <p className="text-[11px] text-stone-500">
                {data?.institution.name}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={logout}
            className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-100"
          >
            <LogOut className="h-3.5 w-3.5" />
            Keluar
          </button>
        </div>

        {data && data.weeks.length > 0 && (
          <div className="mx-auto flex max-w-2xl gap-1.5 overflow-x-auto px-4 pb-3">
            {data.weeks.map((w) => {
              const active = w.id === selectedWeekId;
              return (
                <button
                  key={w.id}
                  type="button"
                  onClick={() => loadData(w.id, selectedStudentId || undefined)}
                  className={`shrink-0 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-emerald-800 text-white shadow-sm"
                      : "bg-stone-100 text-stone-600 hover:bg-stone-200"
                  }`}
                >
                  Pekan {w.week_number}
                </button>
              );
            })}
          </div>
        )}
      </header>

      <main className="mx-auto max-w-2xl space-y-4 px-4 pt-5">
        {bannerMsg && (
          <div className="flex items-start gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <span>{bannerMsg}</span>
          </div>
        )}
        {errorMsg && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
            {errorMsg}
          </div>
        )}

        {!webEnabled ? (
          <section className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-center shadow-sm">
            <h2 className="text-base font-bold text-amber-900">
              Mode Lembar Kertas Sedang Aktif
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-amber-800">
              Saat ini {data?.institution.name} menggunakan lembar mutaba&apos;ah kertas cetak. Hubungi admin atau mentor jika ingin mengaktifkan pengisian harian langsung melalui web.
            </p>
          </section>
        ) : !data?.students.length ? (
          <section className="rounded-2xl border border-stone-200 bg-white p-6 text-center shadow-sm">
            <h2 className="text-base font-bold text-stone-900">
              Akun Belum Terhubung ke Data Siswa
            </h2>
            <p className="mt-2 text-xs text-stone-600">
              Mohon hubungi admin sekolah untuk menautkan akun ini dengan nama siswa/mahasiswa.
            </p>
          </section>
        ) : (
          <>
            {/* Ringkasan & Identitas */}
            <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  {data.students.length > 1 ? (
                    <select
                      value={selectedStudentId}
                      onChange={(e) => loadData(selectedWeekId || undefined, e.target.value)}
                      className="rounded-xl border border-stone-200 bg-stone-50 px-3 py-1.5 text-sm font-bold text-stone-900 outline-none focus:border-emerald-700"
                    >
                      {data.students.map((st) => (
                        <option key={st.id} value={st.id}>
                          {st.full_name} ({st.nis})
                        </option>
                      ))}
                    </select>
                  ) : (
                    <>
                      <h2 className="text-base font-bold text-stone-900">
                        {activeStudent?.full_name}
                      </h2>
                      <p className="text-xs text-stone-500">{activeStudent?.nis}</p>
                    </>
                  )}
                </div>

                <span
                  className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                    data.submission_status === "not_submitted"
                      ? "border-stone-200 bg-stone-100 text-stone-600"
                      : getJobStatusBadgeClass(data.submission_status)
                  }`}
                >
                  {data.submission_status === "not_submitted"
                    ? "Belum diisi pekan ini"
                    : getJobStatusLabel(data.submission_status)}
                </span>
              </div>

              <div className="mt-4">
                <div className="mb-1.5 flex items-center justify-between text-xs">
                  <span className="font-semibold text-stone-600">
                    Capaian Pekan {data.selected_week?.week_number ?? "-"}
                  </span>
                  <span className="font-bold text-emerald-800">
                    {weeklyStats.done}/{weeklyStats.total} ({weeklyStats.pct}%)
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-stone-100">
                  <div
                    className="h-full rounded-full bg-emerald-700 transition-all"
                    style={{ width: `${weeklyStats.pct}%` }}
                  />
                </div>
              </div>
            </section>

            {/* Pilih Hari */}
            <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-bold text-stone-900">Pilih Hari</h3>
                <button
                  type="button"
                  onClick={markAllToday}
                  className="inline-flex items-center gap-1 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 transition hover:bg-emerald-100"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Tandai Semua Hari Ini
                </button>
              </div>
              <div className="grid grid-cols-7 gap-1.5">
                {data.days.map((dayLabel, idx) => {
                  const dayIdx = idx + 1;
                  const active = selectedDay === dayIdx;
                  const count = getDayDoneCount(dayIdx);
                  const totalItems = data.items.length;
                  return (
                    <button
                      key={dayLabel}
                      type="button"
                      onClick={() => setSelectedDay(dayIdx)}
                      className={`flex flex-col items-center justify-center rounded-xl border px-1 py-2.5 text-center transition ${
                        active
                          ? "border-emerald-700 bg-emerald-800 text-white shadow-sm"
                          : count > 0
                            ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                            : "border-stone-200 bg-stone-50 text-stone-600 hover:bg-stone-100"
                      }`}
                    >
                      <span className="text-[11px] font-bold">{dayLabel}</span>
                      <span
                        className={`mt-0.5 text-[10px] font-semibold ${
                          active ? "text-emerald-100" : "text-stone-500"
                        }`}
                      >
                        {count}/{totalItems}
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>

            {/* Daftar Amalan */}
            <div className="space-y-3">
              {groupedItems.map(([category, items]) => (
                <section
                  key={category}
                  className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm"
                >
                  <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-stone-500">
                    {CATEGORY_META[category]?.title ?? category}
                  </h3>
                  <div className="space-y-2">
                    {items.map((item) => {
                      const done = cellStates[`${item.code}:${selectedDay}`] === "done";
                      return (
                        <button
                          key={item.code}
                          type="button"
                          onClick={() => toggleItem(item.code)}
                          className={`flex min-h-[54px] w-full items-center justify-between gap-3 rounded-xl border px-4 py-3 text-left transition ${
                            done
                              ? "border-emerald-600 bg-emerald-50 text-emerald-950"
                              : "border-stone-200 bg-stone-50/40 text-stone-700 hover:bg-stone-50"
                          }`}
                        >
                          <span className="text-sm font-semibold">{item.label}</span>
                          {done ? (
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-700 px-2.5 py-1 text-[11px] font-semibold text-white">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Terlaksana
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-stone-200/80 px-2.5 py-1 text-[11px] font-semibold text-stone-600">
                              <Circle className="h-3.5 w-3.5" />
                              Belum
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          </>
        )}
      </main>

      {webEnabled && data && data.students.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-30 border-t border-stone-200 bg-white/95 px-4 py-3 backdrop-blur-sm">
          <div className="mx-auto max-w-2xl">
            <button
              type="button"
              onClick={handleSaveToday}
              disabled={saving || !selectedStudentId || !selectedWeekId}
              className="flex min-h-[50px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              {saving
                ? "Menyimpan..."
                : `Simpan Mutaba'ah Hari ${data.days[selectedDay - 1] ?? ""}`}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
