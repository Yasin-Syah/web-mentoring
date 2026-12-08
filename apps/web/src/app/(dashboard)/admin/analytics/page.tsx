"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowLeft,
  ArrowUpRight,
  BrainCircuit,
  Loader2,
  LogOut,
  RefreshCw,
  Trees,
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
import { useAuth } from "@/lib/auth";

const QUADRANT_COLORS: Record<QuadrantPoint["quadrant"], string> = {
  Teladan: "#047857",
  Teoretis: "#d97706",
  Praktisi: "#0284c7",
  "Prioritas Intervensi": "#dc2626",
};

const RISK_BADGE: Record<string, string> = {
  Stabil: "bg-emerald-100 text-emerald-800",
  Waspada: "bg-amber-100 text-amber-800",
  "Risiko Penurunan": "bg-rose-100 text-rose-800",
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
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3 text-xs shadow-lg">
      <p className="font-bold text-slate-900">{pt.full_name}</p>
      <p className="text-[11px] text-slate-500">
        {pt.group_name} • {pt.quadrant}
      </p>
      <div className="mt-1.5 space-y-0.5 text-[11px] text-slate-700">
        <p>Pemahaman Kognitif: {pt.comprehension_pct.toFixed(0)}%</p>
        <p>Praktik Yaumiyah: {pt.yaumiyah_completion_pct.toFixed(1)}%</p>
        <p>Gap (Kognitif − Praktik): {pt.cognitive_behavioral_gap.toFixed(1)}</p>
        <p>
          Prediksi GRU: {pt.predicted_next_week_pct !== null ? `${pt.predicted_next_week_pct}%` : "-"} (
          {pt.risk_category})
        </p>
      </div>
      <p className="mt-1.5 text-[10px] font-semibold text-emerald-700">
        Klik titik untuk buka profil siswa →
      </p>
    </div>
  );
}

export default function AdminAnalyticsPage() {
  const { user, isLoading, logout } = useAuth();
  const router = useRouter();

  const [weekId, setWeekId] = useState("");
  const [gradeLevel, setGradeLevel] = useState("");
  const [groupName, setGroupName] = useState("");

  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [quadrant, setQuadrant] = useState<QuadrantPoint[]>([]);
  const [trends, setTrends] = useState<AnalyticsTrendsResponse | null>(null);
  const [loadingData, setLoadingData] = useState(true);
  const [busyAction, setBusyAction] = useState<"etl" | "dl" | null>(null);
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
      setErrorMsg(err instanceof Error ? err.message : "Gagal memuat data BI");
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
    if (user.role !== "admin_sekolah") {
      router.replace("/mentor/sesi/44444444-4444-4444-8444-444444444401");
      return;
    }
    void loadAnalytics();
  }, [isLoading, user, router, loadAnalytics]);

  const handleSyncDw = async () => {
    setBusyAction("etl");
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const res = await syncDw();
      setStatusMsg(
        `Data Warehouse tersinkronisasi (${res.synced.facts_upserted ?? 0} baris fakta terverifikasi).`,
      );
      await loadAnalytics();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal sinkronisasi DW");
    } finally {
      setBusyAction(null);
    }
  };

  const handleRunDlPredict = async () => {
    setBusyAction("dl");
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const accepted = await triggerDlPredict();
      setStatusMsg("Prediksi Multi-Task GRU diterima (HTTP 202), memperbarui skor risiko...");
      for (let i = 0; i < 15; i += 1) {
        await new Promise((r) => setTimeout(r, 700));
        const st = await fetchJobStatus(accepted.job_id);
        if (st.status === "verified") {
          setStatusMsg("Prediksi GRU selesai dan kolom risiko di Data Warehouse telah diperbarui.");
          await loadAnalytics();
          break;
        }
        if (st.status === "failed") {
          setErrorMsg(st.error_message || "Inferensi Multi-Task GRU gagal.");
          break;
        }
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menjalankan prediksi GRU");
    } finally {
      setBusyAction(null);
    }
  };

  if (isLoading || (loadingData && !overview)) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-700" />
      </div>
    );
  }

  const kpis = overview?.kpis;

  return (
    <div className="min-h-screen bg-slate-50 pb-12">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-700 text-white">
              <Trees className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900">
                Business Intelligence &amp; Early Warning GRU
              </h1>
              <p className="text-xs text-slate-500">
                Kimball Star Schema (dw.fact_weekly_mentoring) • Sekolah Alam Purwakarta
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={handleSyncDw}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              {busyAction === "etl" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <RefreshCw className="h-3.5 w-3.5" />
              )}
              Sync DW
            </button>
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={handleRunDlPredict}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
            >
              {busyAction === "dl" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <BrainCircuit className="h-3.5 w-3.5" />
              )}
              Prediksi Risiko GRU
            </button>
            <Link
              href="/admin"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Admin
            </Link>
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-red-50 hover:text-red-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Keluar
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 pt-6 sm:px-6">
        {statusMsg && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
            {statusMsg}
          </div>
        )}
        {errorMsg && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">
            {errorMsg}
          </div>
        )}

        {/* Drill-Down Filters */}
        <section className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Filter Pekan</label>
            <select
              value={weekId}
              onChange={(e) => setWeekId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
            >
              {overview?.filters.weeks.map((w) => (
                <option key={w.week_id} value={w.week_id}>
                  Pekan {w.week_number} ({w.start_date} s.d. {w.end_date})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Filter Jenjang</label>
            <select
              value={gradeLevel}
              onChange={(e) => setGradeLevel(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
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
            <label className="mb-1 block text-xs font-semibold text-slate-600">Filter Kelompok</label>
            <select
              value={groupName}
              onChange={(e) => setGroupName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800"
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

        {/* Strip 4 KPI Cards */}
        {kpis && (
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              title="Rata-rata Amalan Yaumiyah"
              value={`${kpis.avg_yaumiyah_pct.toFixed(1)}%`}
              delta={kpis.delta_yaumiyah_pct}
              suffix="%"
            />
            <KpiCard
              title="Kepatuhan Shalat Wajib"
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
              title="Siswa Perlu Perhatian / Risiko"
              value={`${kpis.at_risk_students_count}`}
              delta={kpis.delta_at_risk_count}
              suffix=" siswa"
              invertDeltaColor
            />
          </section>
        )}

        {/* Quadrant Matrix & Early Warning Panel */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Matriks Kuadran Kognitif vs Praktik
                </h2>
                <p className="text-xs text-slate-500">
                  Klik titik siswa untuk membuka profil historis, perhatian temporal GRU, &amp; catatan sikap.
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5 text-[10px] font-semibold">
                {(Object.keys(QUADRANT_COLORS) as Array<QuadrantPoint["quadrant"]>).map((q) => (
                  <span
                    key={q}
                    className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-slate-700"
                  >
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: QUADRANT_COLORS[q] }}
                    />
                    {q}
                  </span>
                ))}
              </div>
            </div>

            <div className="h-80 w-full">
              {quadrant.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 16, right: 20, bottom: 16, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      type="number"
                      dataKey="comprehension_pct"
                      name="Pemahaman"
                      domain={[0, 100]}
                      unit="%"
                      tick={{ fontSize: 11 }}
                    />
                    <YAxis
                      type="number"
                      dataKey="yaumiyah_completion_pct"
                      name="Yaumiyah"
                      domain={[0, 100]}
                      unit="%"
                      tick={{ fontSize: 11 }}
                    />
                    <ZAxis range={[90, 90]} />
                    <ReferenceLine x={70} stroke="#94a3b8" strokeDasharray="4 4" />
                    <ReferenceLine y={70} stroke="#94a3b8" strokeDasharray="4 4" />
                    <Tooltip content={<QuadrantTooltip />} />
                    <Scatter
                      data={quadrant}
                      className="cursor-pointer"
                      onClick={(node: unknown) => {
                        const pt = (node as { payload?: QuadrantPoint })?.payload ?? (node as QuadrantPoint);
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
                <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-200 text-xs text-slate-400">
                  Belum ada data terverifikasi di Data Warehouse untuk filter ini. Klik Sync DW.
                </div>
              )}
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
            <div className="mb-3 flex items-center gap-2">
              <AlertTriangle className="h-5 w-5 text-amber-600" />
              <div>
                <h2 className="text-base font-bold text-slate-900">Early Warning Siswa Berisiko</h2>
                <p className="text-xs text-slate-500">
                  Prioritas pendampingan berdasarkan prediksi risiko Multi-Task GRU.
                </p>
              </div>
            </div>

            <div className="max-h-80 space-y-2.5 overflow-y-auto pr-1">
              {overview?.early_warning.map((st) => (
                <Link
                  key={st.student_id}
                  href={`/admin/analytics/siswa/${st.student_id}`}
                  className="block rounded-xl border border-slate-200 bg-slate-50 p-3 transition hover:border-emerald-300 hover:bg-emerald-50/40"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-bold text-slate-900">{st.full_name}</p>
                      <p className="text-[11px] text-slate-500">
                        {st.group_name} • {st.mentor_name}
                      </p>
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        RISK_BADGE[st.risk_category] ?? "bg-slate-200 text-slate-700"
                      }`}
                    >
                      {st.risk_category}
                    </span>
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-slate-600">
                    <span>Yaumiyah Pekan Ini: {st.yaumiyah_completion_pct.toFixed(1)}%</span>
                    <span className="font-semibold text-slate-800">
                      Prediksi Pekan Depan:{" "}
                      {st.predicted_next_week_pct !== null ? `${st.predicted_next_week_pct}%` : "-"}
                    </span>
                  </div>
                </Link>
              ))}
              {(!overview || overview.early_warning.length === 0) && (
                <div className="rounded-xl border border-dashed border-slate-200 py-10 text-center text-xs text-slate-400">
                  Tidak ada siswa dalam kategori risiko Waspada / Penurunan pada pekan ini.
                </div>
              )}
            </div>
          </section>
        </div>

        {/* Weekly Trends & Category Breakdown */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-1 text-base font-bold text-slate-900">Tren Capaian Pekanan</h2>
            <p className="mb-4 text-xs text-slate-500">
              Perkembangan rata-rata amalan yaumiyah, shalat wajib, dan pemahaman materi.
            </p>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trends?.weekly_trends ?? []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line
                    type="monotone"
                    dataKey="avg_yaumiyah_pct"
                    name="Yaumiyah (%)"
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
                    name="Pemahaman (%)"
                    stroke="#d97706"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-1 text-base font-bold text-slate-900">
              Breakdown Kategori Amalan Yaumiyah
            </h2>
            <p className="mb-4 text-xs text-slate-500">
              Persentase keterlaksanaan terverifikasi pada kategori Wajib, Sunnah, Al-Quran, dan Akhlak.
            </p>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trends?.category_breakdown ?? []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="completion_pct" name="Capaian (%)" fill="#0d9488" radius={[6, 6, 0, 0]} />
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
      : "bg-slate-100 text-slate-600";

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium text-slate-500">{title}</p>
      <div className="mt-2 flex items-baseline justify-between gap-2">
        <p className="text-2xl font-bold text-slate-900">{value}</p>
        <span className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[11px] font-semibold ${badgeCls}`}>
          {isPositive && <ArrowUpRight className="h-3.5 w-3.5" />}
          {isNegative && <ArrowDownRight className="h-3.5 w-3.5" />}
          {delta > 0 ? `+${delta}${suffix}` : `${delta}${suffix}`}
        </span>
      </div>
      <p className="mt-1 text-[11px] text-slate-400">vs pekan sebelumnya</p>
    </div>
  );
}
