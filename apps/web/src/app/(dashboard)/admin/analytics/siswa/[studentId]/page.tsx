"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, BrainCircuit, Loader2, Trees } from "lucide-react";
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
import { StudentAnalyticsDetail, fetchStudentAnalytics } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const RISK_BADGE: Record<string, string> = {
  Stabil: "bg-emerald-100 text-emerald-800 border-emerald-300",
  Waspada: "bg-amber-100 text-amber-800 border-amber-300",
  "Risiko Penurunan": "bg-rose-100 text-rose-800 border-rose-300",
};

export default function StudentAnalyticsDetailPage() {
  const params = useParams<{ studentId: string }>();
  const studentId = params.studentId;
  const router = useRouter();
  const { user, isLoading } = useAuth();

  const [detail, setDetail] = useState<StudentAnalyticsDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    setLoading(true);
    fetchStudentAnalytics(studentId)
      .then(setDetail)
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Gagal memuat profil siswa"))
      .finally(() => setLoading(false));
  }, [isLoading, user, router, studentId]);

  const chartData = useMemo(() => {
    if (!detail) return [];
    const points = detail.history.map((h) => ({
      label: h.label,
      actual: h.yaumiyah_completion_pct,
      forecast: null as number | null,
    }));
    if (points.length > 0 && detail.forecast.predicted_next_week_pct !== null) {
      // Connect last actual point smoothly to dashed forecast point
      const last = points[points.length - 1];
      points[points.length - 1] = { ...last, forecast: last.actual };
      points.push({
        label: `Pekan ${detail.forecast.next_week_number} (Prediksi)`,
        actual: null as unknown as number,
        forecast: detail.forecast.predicted_next_week_pct,
      });
    }
    return points;
  }, [detail]);

  if (isLoading || loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-700" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 pb-12">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-700 text-white">
              <Trees className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900">
                {detail?.student.full_name ?? "Profil Analitik Siswa"}
              </h1>
              <p className="text-xs text-slate-500">
                NIS: {detail?.student.nis} • {detail?.student.group_name} ({detail?.student.grade_level})
              </p>
            </div>
          </div>

          <Link
            href="/admin/analytics"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Kembali ke Dashboard BI
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 pt-6 sm:px-6">
        {errorMsg && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">
            {errorMsg}
          </div>
        )}

        {detail && (
          <>
            {/* Forecast Summary Banner */}
            <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
                  <BrainCircuit className="h-6 w-6" />
                </div>
                <div>
                  <p className="text-xs font-medium text-slate-500">
                    Prediksi Multi-Task GRU — Pekan {detail.forecast.next_week_number}
                  </p>
                  <p className="text-2xl font-bold text-slate-900">
                    {detail.forecast.predicted_next_week_pct !== null
                      ? `${detail.forecast.predicted_next_week_pct}%`
                      : "Belum diprediksi"}
                  </p>
                </div>
              </div>

              <span
                className={`rounded-full border px-3.5 py-1 text-xs font-bold ${
                  RISK_BADGE[detail.forecast.risk_category] ?? "bg-slate-100 text-slate-700"
                }`}
              >
                Status Risiko: {detail.forecast.risk_category}
              </span>
            </section>

            {/* Historical + Dashed Forecast Chart & Attention Weights */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
                <h2 className="mb-1 text-base font-bold text-slate-900">
                  Trajektori Historis &amp; Prediksi Pekan Depan
                </h2>
                <p className="mb-4 text-xs text-slate-500">
                  Garis solid = capaian terverifikasi; garis putus-putus = prediksi GRU pekan berikutnya.
                </p>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line
                        type="monotone"
                        dataKey="actual"
                        name="Capaian Aktual (%)"
                        stroke="#047857"
                        strokeWidth={2.5}
                        dot={{ r: 4 }}
                        connectNulls={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="forecast"
                        name="Prediksi Pekan Depan (%)"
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

              <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
                <h2 className="mb-1 text-base font-bold text-slate-900">
                  Bobot Temporal Attention GRU
                </h2>
                <p className="mb-4 text-xs text-slate-500">
                  Menunjukkan pekan historis mana yang paling memengaruhi prediksi risiko siswa.
                </p>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={detail.forecast.attention_weights}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="week" tick={{ fontSize: 11 }} />
                      <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="weight" name="Bobot Attention" fill="#0d9488" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </div>

            {/* Mentor Attitude Notes & Weekly Table */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="mb-3 text-base font-bold text-slate-900">
                Riwayat Mingguan &amp; Catatan Sikap Mentor
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-3">Pekan</th>
                      <th className="py-2 pr-3">Yaumiyah</th>
                      <th className="py-2 pr-3">Shalat Wajib</th>
                      <th className="py-2 pr-3">Pemahaman</th>
                      <th className="py-2 pr-3">Sentimen</th>
                      <th className="py-2">Catatan Sikap Mentor</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {detail.history.map((h) => (
                      <tr key={h.week_id}>
                        <td className="py-2.5 pr-3 font-semibold text-slate-800">{h.label}</td>
                        <td className="py-2.5 pr-3">{h.yaumiyah_completion_pct.toFixed(1)}%</td>
                        <td className="py-2.5 pr-3">{h.mandatory_prayer_pct.toFixed(1)}%</td>
                        <td className="py-2.5 pr-3">
                          {h.comprehension_score !== null ? `${h.comprehension_score} / 5` : "N/A"}
                        </td>
                        <td className="py-2.5 pr-3">
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                            {h.sentiment}
                          </span>
                        </td>
                        <td className="py-2.5 text-slate-600">{h.attitude_notes || "-"}</td>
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
