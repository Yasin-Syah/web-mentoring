"use client";

import React, { useState } from "react";
import { BookOpenCheck, Loader2, Lock, Mail, Trees } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";

const DEMO_ACCOUNTS = [
  {
    label: "Admin Sekolah",
    sub: "Ustadz Ahmad Fauzi",
    email: "admin@sekolahalampurwakarta.sch.id",
    password: "password123",
  },
  {
    label: "Mentor SD-5",
    sub: "Ustadz Salman Al-Farisi",
    email: "salman@sekolahalampurwakarta.sch.id",
    password: "password123",
  },
  {
    label: "Mentor SMP-7",
    sub: "Ustadzah Aisyah Rahmawati",
    email: "aisyah@sekolahalampurwakarta.sch.id",
    password: "password123",
  },
];

export default function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Belum dapat terhubung ke server sekolah. Silakan coba beberapa saat lagi.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const quickLogin = async (demoEmail: string, demoPassword: string) => {
    setEmail(demoEmail);
    setPassword(demoPassword);
    setError(null);
    setSubmitting(true);
    try {
      await login(demoEmail, demoPassword);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Belum dapat terhubung ke server sekolah. Silakan coba beberapa saat lagi.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#FAF8F5] px-4 py-10">
      <div className="w-full max-w-md overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm">
        <div className="border-b border-stone-100 bg-emerald-900 px-6 py-7 text-white">
          <div className="flex items-center gap-3.5">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-emerald-800/90 text-emerald-100 ring-1 ring-white/15">
              <Trees className="h-6 w-6" />
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-emerald-200">
                Sekolah Alam Purwakarta
              </p>
              <h1 className="text-xl font-bold tracking-tight text-white">
                Portal Mentoring Islami
              </h1>
            </div>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-emerald-100/95">
            Sistem Pendampingan &amp; Pemantauan Mentoring Islami
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 px-6 py-6">
          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
              {error}
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-stone-700" htmlFor="email">
              Email Sekolah
            </label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-stone-400" />
              <input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="nama@sekolahalampurwakarta.sch.id"
                className="w-full rounded-xl border border-stone-200 bg-stone-50/40 py-2.5 pl-10 pr-3.5 text-sm text-stone-900 outline-none transition focus:border-emerald-700 focus:bg-white focus:ring-2 focus:ring-emerald-100"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-stone-700" htmlFor="password">
              Kata Sandi
            </label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-stone-400" />
              <input
                id="password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-stone-200 bg-stone-50/40 py-2.5 pl-10 pr-3.5 text-sm text-stone-900 outline-none transition focus:border-emerald-700 focus:bg-white focus:ring-2 focus:ring-emerald-100"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <BookOpenCheck className="h-4 w-4" />}
            Masuk
          </button>

          <div className="border-t border-stone-100 pt-4">
            <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-stone-400">
              Akun Uji Coba
            </p>
            <div className="grid grid-cols-1 gap-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  disabled={submitting}
                  onClick={() => quickLogin(acc.email, acc.password)}
                  className="flex items-center justify-between rounded-xl border border-stone-200 bg-stone-50/70 px-3.5 py-2.5 text-left transition hover:border-emerald-300 hover:bg-emerald-50/50"
                >
                  <div>
                    <p className="text-xs font-semibold text-stone-800">{acc.label}</p>
                    <p className="text-[11px] text-stone-500">{acc.sub}</p>
                  </div>
                  <span className="rounded-lg bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-800 ring-1 ring-stone-200">
                    Pilih
                  </span>
                </button>
              ))}
            </div>
          </div>
        </form>
      </div>
    </main>
  );
}
