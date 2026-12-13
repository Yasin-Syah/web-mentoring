"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Loader2,
  RefreshCw,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import {
  AnalyticsOverviewResponse,
  AnalyticsTrendsResponse,
  QuadrantPoint,
  fetchAnalyticsOverview,
  fetchAnalyticsQuadrant,
  fetchAnalyticsTrends,
  fetchJobStatus,
  syncDw,
  triggerDlPredict,
} from "@/lib/api";
import { AdminHeader } from "@/components/AdminHeader";
import { useAuth } from "@/lib/auth";
import {
  getQuadrantDescription,
  getQuadrantLabel,
  getRiskBadgeClass,
  getRiskLabel,
} from "@/lib/uiLabels";

const QUADRANT_COLORS: Record<QuadrantPoint["quadrant"], string> = {
  Teladan: "#047857",
  Teoretis: "#d97706",
  Praktisi: "#0284c7",
  "Prioritas Intervensi": "#dc2626",
};

function QuadrantTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload?: QuadrantPoint }>;
}) {
  if (!active || !payload || !payload[0]?.payload) return null;
  const pt = payload[0].payload;
  const quadLabel = getQuadrantLabel(pt.quadrant);
  return (
    <div className="rounded-2xl border border-stone-200 bg-white p-3.5 text-xs shadow-lg">
      <p className="font-bold text-stone-900">{pt.full_name}</p>
      <p className="text-[11px] text-stone-500">
        {pt.group_name} • {quadLabel}
      </p>
      <div className="mt-2 space-y-1 text-[11px] text-stone-700">
        <p>Pemahaman Materi: {pt.comprehension_pct.toFixed(0)}%</p>
        <p>Amalan Harian: {pt.yaumiyah_completion_pct.toFixed(1)}%</p>
        <p>
          Perkiraan Pekan Depan:{" "}
          {pt.predicted_next_week_pct !== null ? `${pt.predicted_next_week_pct}%` : "Belum tersedia"} (
          {getRiskLabel(pt.risk_category)})
        </p>
      </div>
      <p className="mt-2 text-[10px] font-semibold text-emerald-700">
        Klik titik untuk lihat detail siswa →
      </p>
    </div>
  );
}

function SimplePercentTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ name?: string; value?: number; color?: string }>;
  label?: string;
}) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="rounded-xl border border-stone-200 bg-white p-3 text-xs shadow-lg">
      <p className="mb-1.5 font-bold text-stone-900">{label}</p>
      <div className="space-y-1">
        {payload.map((entry, idx) => (
          <div key={idx} className="flex items-center justify-between gap-4 text-[11px]">
            <span className="flex items-center gap-1.5 text-stone-600">
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: entry.color || "#047857" }}
              />
              {entry.name}
            </span>
            <span className="font-bold text-stone-900">
              {typeof entry.value === "number" ? `${entry.value.toFixed(1)}%` : "-"}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function AdminAnalyticsPage() {
  const { user, activeInstitution, isLoading, logout } = useAuth();
  const router = useRouter();

  const [weekId, setWeekId] = useState("");
  const [gradeLevel, setGradeLevel] = useState("");
  const [groupName, setGroupName] = useState("");

  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [quadrant, setQuadrant] = useState<QuadrantPoint[]>([]);
  const [trends, setTrends] = useState<AnalyticsTrendsResponse | null>(null);
  const [loadingData, setLoadingData] = useState(true);
  const [refreshingAll, setRefreshingAll] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoadingData(true);
    setErrorMsg(null);
    try {
      const filters = {
        weekId: weekId || undefined,
        gradeLevel: gradeLevel || undefined,
        groupName: groupName || undefined,
      };
      const [ov, qd, tr] = await Promise.all([
        fetchAnalyticsOverview(filters),
        fetchAnalyticsQuadrant(filters),
        fetchAnalyticsTrends(filters),
      ]);
      setOverview(ov);
      setQuadrant(qd.points);
      setTrends(tr);
      if (!weekId && ov.selected_week?.week_id) {
        setWeekId(ov.selected_week.week_id);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal memuat laporan perkembangan");
    } finally {
      setLoadingData(false);
    }
  }, [weekId, gradeLevel, groupName]);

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
      router.replace("/mentor/sesi/44444444-4444-4444-8444-444444444401");
      return;
    }
    void loadAnalytics();
  }, [isLoading, user, activeInstitution, router, loadAnalytics]);

  const handleRefreshAll = async () => {
    setRefreshingAll(true);
    setStatusMsg("Menghimpun laporan terbaru dan memperbarui perkiraan pekan depan...");
    setErrorMsg(null);
    try {
      await syncDw();
      const accepted = await triggerDlPredict();
      for (let i = 0; i < 15; i += 1) {
        await new Promise((r) => setTimeout(r, 700));
        const st = await fetchJobStatus(accepted.job_id);
        if (st.status === "verified") {
          await loadAnalytics();
          setStatusMsg("Rekap perkembangan dan perkiraan pekan depan berhasil diperbarui.");
          return;
        }
        if (st.status === "failed") {
          await loadAnalytics();
          setErrorMsg(st.error_message || "Perhitungan perkiraan belum dapat diselesaikan.");
          return;
        }
      }
      await loadAnalytics();
      setStatusMsg("Rekap laporan terbaru sudah ditampilkan.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal memperbarui rekap perkembangan");
    } finally {
      setRefreshingAll(false);
    }
  };

  if (isLoading || (loadingData && !overview)) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5]">
        <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white px-5 py-3.5 shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-medium text-stone-700">Memuat laporan perkembangan...</span>
        </div>
      </div>
    );
  }

  const kpis = overview?.kpis;

  return (
    <div className="min-h-screen bg-[#FAF8F5] pb-14">
      <AdminHeader userName={user?.full_name} onLogout={logout} />

      <main className="mx-auto max-w-6xl space-y-6 px-4 pt-6 sm:px-6">
        {/* Baris Judul & Aksi Gabungan */}
        <section className="flex flex-col gap-3 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-bold text-stone-900">
              Laporan &amp; Perkembangan Mentoring Siswa
            </h2>
            <p className="mt-0.5 text-xs text-stone-500">
              Pantau capaian amalan harian, keseimbangan pemahaman materi, serta siswa yang memerlukan pendampingan lebih dekat.
            </p>
          </div>
          <button
            type="button"
            disabled={refreshingAll}
            onClick={handleRefreshAll}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60 sm:text-sm"
          >
            {refreshingAll ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <RefreshCw className="h-4 w-4" />
            )}
            Perbarui Rekap &amp; Perkiraan
          </button>
        </section>

        {statusMsg && (
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
            {statusMsg}
          </div>
        )}
        {errorMsg && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
            {errorMsg}
          </div>
        )}

        {/* Filter Pekan, Jenjang, Kelompok */}
        <section className="grid grid-cols-1 gap-3.5 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-semibold text-stone-600">Pilih Pekan</label>
            <select
              value={weekId}
              onChange={(e) => setWeekId(e.target.value)}
              className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none focus:border-emerald-700"
            >
              {overview?.filters.weeks.map((w) => (
                <option key={w.week_id} value={w.week_id}>
                  Pekan {w.week_number} ({w.start_date} s.d. {w.end_date})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-semibold text-stone-600">Jenjang</label>
            <select
              value={gradeLevel}
              onChange={(e) => setGradeLevel(e.target.value)}
              className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none focus:border-emerald-700"
            >
              <option value="">Semua Jenjang</option>
              {overview?.filters.grade_levels.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-semibold text-stone-600">Kelompok</label>
            <select
              value={groupName}
              onChange={(e) => setGroupName(e.target.value)}
              className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none focus:border-emerald-700"
            >
              <option value="">Semua Kelompok</option>
              {overview?.filters.groups.map((grp) => (
                <option key={grp} value={grp}>
                  {grp}
                </option>
              ))}
            </select>
          </div>
        </section>

        {/* 4 Kartu Ringkasan Utama */}
        {kpis && (
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              title="Rata-rata Amalan Harian"
              value={`${kpis.avg_yaumiyah_pct.toFixed(1)}%`}
              delta={kpis.delta_yaumiyah_pct}
              suffix="%"
            />
            <KpiCard
              title="Kedisiplinan Shalat Wajib"
              value={`${kpis.avg_mandatory_prayer_pct.toFixed(1)}%`}
              delta={kpis.delta_mandatory_prayer_pct}
              suffix="%"
            />
            <KpiCard
              title="Kehadiran Mentor"
              value={`${kpis.mentor_attendance_pct.toFixed(1)}%`}
              delta={kpis.delta_mentor_attendance_pct}
              suffix="%"
            />
            <KpiCard
              title="Siswa Perlu Perhatian"
              value={`${kpis.at_risk_students_count}`}
              delta={kpis.delta_at_risk_count}
              suffix=" siswa"
              invertDeltaColor
            />
          </section>
        )}

        {/* Peta Keseimbangan Pemahaman & Daftar Siswa Prioritas */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm lg:col-span-7">
            <div className="mb-3 flex flex-col gap-2">
              <div>
                <h2 className="text-base font-bold text-stone-900">
                  Keseimbangan Pemahaman Materi &amp; Praktik Ibadah
                </h2>
                <p className="mt-0.5 text-xs text-stone-500">
                  Klik titik pada grafik untuk melihat riwayat pekanan dan saran pendampingan siswa.
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5 text-[11px] font-semibold">
                {(Object.keys(QUADRANT_COLORS) as Array<QuadrantPoint["quadrant"]>).map((q) => (
                  <span
                    key={q}
                    title={getQuadrantDescription(q)}
                    className="inline-flex items-center gap-1.5 rounded-full border border-stone-200 bg-stone-50 px-2.5 py-0.5 text-stone-700"
                  >
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: QUADRANT_COLORS[q] }}
                    />
                    {getQuadrantLabel(q)}
                  </span>
                ))}
              </div>
            </div>

            <div className="h-80 w-full">
              {quadrant.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 16, right: 20, bottom: 20, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                    <XAxis
                      type="number"
                      dataKey="comprehension_pct"
                      name="Pemahaman Materi"
                      domain={[0, 100]}
                      unit="%"
                      tick={{ fontSize: 11, fill: "#57534e" }}
                    />
                    <YAxis
                      type="number"
                      dataKey="yaumiyah_completion_pct"
                      name="Amalan Harian"
                      domain={[0, 100]}
                      unit="%"
                      tick={{ fontSize: 11, fill: "#57534e" }}
                    />
                    <ZAxis range={[95, 95]} />
                    <ReferenceLine x={70} stroke="#a8a29e" strokeDasharray="4 4" />
                    <ReferenceLine y={70} stroke="#a8a29e" strokeDasharray="4 4" />
                    <Tooltip content={<QuadrantTooltip />} />
                    <Scatter
                      data={quadrant}
                      className="cursor-pointer"
                      onClick={(node: unknown) => {
                        const pt =
                          (node as { payload?: QuadrantPoint })?.payload ?? (node as QuadrantPoint);
                        if (pt?.student_id) {
                          router.push(`/admin/analytics/siswa/${pt.student_id}`);
                        }
                      }}
                    >
                      {quadrant.map((pt) => (
                        <Cell key={pt.student_id} fill={QUADRANT_COLORS[pt.quadrant]} />
                      ))}
                    </Scatter>
                  </ScatterChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-stone-200 px-4 text-center text-xs text-stone-400">
                  Belum ada catatan terverifikasi pada filter ini. Klik tombol &ldquo;Perbarui Rekap &amp; Perkiraan&rdquo; di atas setelah mentor mengonfirmasi laporan.
                </div>
              )}
            </div>
          </section>

          <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm lg:col-span-5">
            <div className="mb-3.5 flex items-start gap-2.5">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-amber-100 text-amber-800">
                <AlertTriangle className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-base font-bold text-stone-900">
                  Siswa Perlu Pendampingan Prioritas
                </h2>
                <p className="text-xs text-stone-500">
                  Siswa yang membutuhkan perhatian lebih agar capaian ibadah dan pemahamannya tetap terjaga.
                </p>
              </div>
            </div>

            <div className="max-h-80 space-y-2.5 overflow-y-auto pr-1">
              {overview?.early_warning.map((st) => (
                <Link
                  key={st.student_id}
                  href={`/admin/analytics/siswa/${st.student_id}`}
                  className="block rounded-2xl border border-stone-200 bg-stone-50/70 p-3.5 transition hover:border-emerald-300 hover:bg-emerald-50/40"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-bold text-stone-900">{st.full_name}</p>
                      <p className="mt-0.5 text-[11px] text-stone-500">
                        {st.group_name} • {st.mentor_name}
                      </p>
                    </div>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${getRiskBadgeClass(
                        st.risk_category,
                      )}`}
                    >
                      {getRiskLabel(st.risk_category)}
                    </span>
                  </div>
                  <div className="mt-2.5 flex items-center justify-between text-[11px] text-stone-600">
                    <span>Amalan Pekan Ini: {st.yaumiyah_completion_pct.toFixed(1)}%</span>
                    <span className="font-semibold text-stone-800">
                      Perkiraan Pekan Depan:{" "}
                      {st.predicted_next_week_pct !== null
                        ? `${st.predicted_next_week_pct}%`
                        : "-"}
                    </span>
                  </div>
                </Link>
              ))}
              {(!overview || overview.early_warning.length === 0) && (
                <div className="rounded-xl border border-dashed border-stone-200 py-10 text-center text-xs text-stone-400">
                  Alhamdulillah, seluruh siswa terpantau konsisten pada pekan ini.
                </div>
              )}
            </div>
          </section>
        </div>

        {/* Grafik Tren Pekanan & Rincian Kategori Amalan */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-1 text-base font-bold text-stone-900">Perkembangan per Pekan</h2>
            <p className="mb-4 text-xs text-stone-500">
              Tren rata-rata amalan harian, shalat wajib, dan pemahaman materi dari pekan ke pekan.
            </p>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trends?.weekly_trends ?? []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#57534e" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#57534e" }} />
                  <Tooltip content={<SimplePercentTooltip />} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line
                    type="monotone"
                    dataKey="avg_yaumiyah_pct"
                    name="Amalan Harian (%)"
                    stroke="#047857"
                    strokeWidth={2.5}
                    dot={{ r: 4 }}
                  />
                  <Line
                    type="monotone"
                    dataKey="avg_mandatory_prayer_pct"
                    name="Shalat Wajib (%)"
                    stroke="#0284c7"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                  />
                  <Line
                    type="monotone"
                    dataKey="avg_comprehension_pct"
                    name="Pemahaman Materi (%)"
                    stroke="#d97706"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>

          <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-1 text-base font-bold text-stone-900">
              Capaian per Kategori Amalan
            </h2>
            <p className="mb-4 text-xs text-stone-500">
              Persentase keterlaksanaan pada kategori Ibadah Wajib, Sunnah, Al-Qur&apos;an, dan Akhlak.
            </p>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trends?.category_breakdown ?? []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#57534e" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#57534e" }} />
                  <Tooltip content={<SimplePercentTooltip />} />
                  <Bar
                    dataKey="completion_pct"
                    name="Capaian Amalan (%)"
                    fill="#047857"
                    radius={[8, 8, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}

function KpiCard({
  title,
  value,
  delta,
  suffix,
  invertDeltaColor = false,
}: {
  title: string;
  value: string;
  delta: number;
  suffix: string;
  invertDeltaColor?: boolean;
}) {
  const isPositive = delta > 0;
  const isNegative = delta < 0;
  const good = invertDeltaColor ? isNegative : isPositive;
  const bad = invertDeltaColor ? isPositive : isNegative;

  const badgeCls = good
    ? "bg-emerald-50 text-emerald-700"
    : bad
      ? "bg-rose-50 text-rose-700"
      : "bg-stone-100 text-stone-600";

  return (
    <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium text-stone-500">{title}</p>
      <div className="mt-2 flex items-baseline justify-between gap-2">
        <p className="text-2xl font-bold text-stone-900">{value}</p>
        <span
          className={`inline-flex items-center gap-0.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${badgeCls}`}
        >
          {isPositive && <ArrowUpRight className="h-3.5 w-3.5" />}
          {isNegative && <ArrowDownRight className="h-3.5 w-3.5" />}
          {delta > 0 ? `+${delta}${suffix}` : `${delta}${suffix}`}
        </span>
      </div>
      <p className="mt-1 text-[11px] text-stone-400">dibanding pekan sebelumnya</p>
    </div>
  );
}
