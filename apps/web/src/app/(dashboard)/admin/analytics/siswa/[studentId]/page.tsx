"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, HeartHandshake, Loader2, Sparkles } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AdminHeader } from "@/components/AdminHeader";
import { StudentAnalyticsDetail, fetchStudentAnalytics } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  getGuidanceSuggestion,
  getRiskBadgeClass,
  getRiskLabel,
  getSentimentLabel,
} from "@/lib/uiLabels";

function StudentChartTooltip({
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

export default function StudentAnalyticsDetailPage() {
  const params = useParams<{ studentId: string }>();
  const studentId = params.studentId;
  const router = useRouter();
  const { user, activeInstitution, isLoading, logout } = useAuth();

  const [detail, setDetail] = useState<StudentAnalyticsDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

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
    setLoading(true);
    fetchStudentAnalytics(studentId)
      .then(setDetail)
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Gagal memuat profil siswa"))
      .finally(() => setLoading(false));
  }, [isLoading, user, activeInstitution, router, studentId]);

  const chartData = useMemo(() => {
    if (!detail) return [];
    const points = detail.history.map((h) => ({
      label: h.label,
      actual: h.yaumiyah_completion_pct,
      forecast: null as number | null,
    }));
    if (points.length > 0 && detail.forecast.predicted_next_week_pct !== null) {
      const last = points[points.length - 1];
      points[points.length - 1] = { ...last, forecast: last.actual };
      points.push({
        label: `Pekan ${detail.forecast.next_week_number} (Perkiraan)`,
        actual: null as unknown as number,
        forecast: detail.forecast.predicted_next_week_pct,
      });
    }
    return points;
  }, [detail]);

  const influenceData = useMemo(() => {
    if (!detail) return [];
    return detail.forecast.attention_weights.map((item) => ({
      week: item.week,
      influencePct: Math.round(item.weight * 100),
    }));
  }, [detail]);

  if (isLoading || loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5]">
        <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white px-5 py-3.5 shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-medium text-stone-700">Memuat profil perkembangan siswa...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#FAF8F5] pb-14">
      <AdminHeader userName={user?.full_name} onLogout={logout} />

      <main className="mx-auto max-w-6xl space-y-6 px-4 pt-6 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <Link
              href="/admin/analytics"
              className="mb-2 inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-800 hover:underline"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Kembali ke Laporan &amp; Perkembangan
            </Link>
            <h2 className="text-xl font-bold text-stone-900">
              {detail?.student.full_name ?? "Profil Perkembangan Siswa"}
            </h2>
            <p className="text-xs text-stone-500">
              NIS: {detail?.student.nis} • {detail?.student.group_name} ({detail?.student.grade_level})
            </p>
          </div>
        </div>

        {errorMsg && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
            {errorMsg}
          </div>
        )}

        {detail && (
          <>
            {/* Ringkasan Perkiraan Pekan Depan & Saran Pendampingan */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
              <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm lg:col-span-5">
                <div className="flex items-center gap-3.5">
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-800">
                    <Sparkles className="h-6 w-6" />
                  </div>
                  <div>
                    <p className="text-xs font-medium text-stone-500">
                      Perkiraan Pekan Depan — Pekan {detail.forecast.next_week_number}
                    </p>
                    <p className="text-2xl font-bold text-stone-900">
                      {detail.forecast.predicted_next_week_pct !== null
                        ? `${detail.forecast.predicted_next_week_pct}%`
                        : "Belum tersedia"}
                    </p>
                  </div>
                </div>

                <span
                  className={`rounded-full border px-3.5 py-1 text-xs font-bold ${getRiskBadgeClass(
                    detail.forecast.risk_category,
                  )}`}
                >
                  {getRiskLabel(detail.forecast.risk_category)}
                </span>
              </section>

              <section className="flex items-start gap-3.5 rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5 shadow-sm lg:col-span-7">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-emerald-800 ring-1 ring-emerald-200">
                  <HeartHandshake className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-emerald-950">Saran Pendampingan</h3>
                  <p className="mt-1 text-xs leading-relaxed text-emerald-900">
                    {getGuidanceSuggestion(
                      detail.forecast.risk_category,
                      detail.student.full_name,
                    )}
                  </p>
                </div>
              </section>
            </div>

            {/* Grafik Riwayat + Perkiraan & Faktor Pekan yang Memengaruhi */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm lg:col-span-7">
                <h2 className="mb-1 text-base font-bold text-stone-900">
                  Riwayat Capaian &amp; Perkiraan Pekan Depan
                </h2>
                <p className="mb-4 text-xs text-stone-500">
                  Garis hijau menunjukkan capaian amalan nyata setiap pekan; garis putus-putus menunjukkan perkiraan pekan berikutnya.
                </p>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#57534e" }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#57534e" }} />
                      <Tooltip content={<StudentChartTooltip />} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line
                        type="monotone"
                        dataKey="actual"
                        name="Capaian Nyata (%)"
                        stroke="#047857"
                        strokeWidth={2.5}
                        dot={{ r: 4 }}
                        connectNulls={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="forecast"
                        name="Perkiraan Pekan Depan (%)"
                        stroke="#d97706"
                        strokeWidth={2.5}
                        strokeDasharray="5 5"
                        dot={{ r: 5 }}
                        connectNulls={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm lg:col-span-5">
                <h2 className="mb-1 text-base font-bold text-stone-900">
                  Pekan yang Paling Memengaruhi Perkiraan
                </h2>
                <p className="mb-4 text-xs text-stone-500">
                  Menunjukkan pekan mana dari riwayat sebelumnya yang paling banyak membentuk perkiraan kondisi siswa saat ini.
                </p>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={influenceData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                      <XAxis dataKey="week" tick={{ fontSize: 11, fill: "#57534e" }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#57534e" }} unit="%" />
                      <Tooltip content={<StudentChartTooltip />} />
                      <Bar
                        dataKey="influencePct"
                        name="Tingkat Pengaruh (%)"
                        fill="#047857"
                        radius={[8, 8, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </div>

            {/* Riwayat Mingguan & Catatan Mentor */}
            <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <h2 className="mb-3 text-base font-bold text-stone-900">
                Riwayat Mingguan &amp; Catatan Mentor
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-stone-200 text-stone-500">
                      <th className="py-2.5 pr-3 font-semibold">Pekan</th>
                      <th className="py-2.5 pr-3 font-semibold">Amalan Harian</th>
                      <th className="py-2.5 pr-3 font-semibold">Shalat Wajib</th>
                      <th className="py-2.5 pr-3 font-semibold">Pemahaman</th>
                      <th className="py-2.5 pr-3 font-semibold">Suasana &amp; Sikap</th>
                      <th className="py-2.5 font-semibold">Catatan Mentor</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {detail.history.map((h) => (
                      <tr key={h.week_id} className="hover:bg-stone-50/50">
                        <td className="py-3 pr-3 font-semibold text-stone-800">{h.label}</td>
                        <td className="py-3 pr-3">{h.yaumiyah_completion_pct.toFixed(1)}%</td>
                        <td className="py-3 pr-3">{h.mandatory_prayer_pct.toFixed(1)}%</td>
                        <td className="py-3 pr-3">
                          {h.comprehension_score !== null ? `${h.comprehension_score} / 5` : "Tidak hadir"}
                        </td>
                        <td className="py-3 pr-3">
                          <span className="rounded-full border border-stone-200 bg-stone-50 px-2.5 py-0.5 text-[11px] font-semibold text-stone-700">
                            {getSentimentLabel(h.sentiment)}
                          </span>
                        </td>
                        <td className="py-3 text-stone-600">{h.attitude_notes || "-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
