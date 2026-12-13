"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { BookOpenCheck, Eye, EyeOff, Loader2, Lock, Mail, Trees } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ApiError, PublicAccount, fetchPublicAccounts } from "@/lib/api";

const DEFAULT_TEST_PASSWORD = "password123";

export default function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedHint, setSelectedHint] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [accounts, setAccounts] = useState<PublicAccount[]>([]);
  const [loadingAccounts, setLoadingAccounts] = useState(true);
  const [institutionFilter, setInstitutionFilter] = useState("");
  const passwordInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    let active = true;
    fetchPublicAccounts()
      .then((rows) => {
        if (active) setAccounts(rows);
      })
      .catch(() => {
        if (active) setAccounts([]);
      })
      .finally(() => {
        if (active) setLoadingAccounts(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const institutionOptions = useMemo(() => {
    const names = Array.from(new Set(accounts.map((a) => a.institution_name).filter(Boolean)));
    return names;
  }, [accounts]);

  const filteredAccounts = useMemo(() => {
    if (!institutionFilter) return accounts;
    return accounts.filter((a) => a.institution_name === institutionFilter);
  }, [accounts, institutionFilter]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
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

  const handleSelectAccount = async (acc: PublicAccount) => {
    setEmail(acc.email);
    setPassword(DEFAULT_TEST_PASSWORD);
    setError(null);
    setSelectedHint(null);
    setSubmitting(true);
    try {
      await login(acc.email, DEFAULT_TEST_PASSWORD);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setPassword("");
        setSelectedHint(
          "Akun ini menggunakan kata sandi khusus. Silakan masukkan kata sandinya lalu klik Masuk.",
        );
        passwordInputRef.current?.focus();
      } else if (err instanceof ApiError) {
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
                Platform Pembinaan Islami
              </p>
              <h1 className="text-xl font-bold tracking-tight text-white">
                Portal Mentoring Islami
              </h1>
            </div>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-emerald-100/95">
            Sistem Pendampingan &amp; Pemantauan Mentoring Sekolah &amp; Kampus
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 px-6 py-6">
          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
              {error}
            </div>
          )}

          {selectedHint && !error && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-medium text-emerald-900">
              {selectedHint}
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-stone-700" htmlFor="email">
              Email Akun
            </label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3.5 top-3 h-4 w-4 text-stone-400" />
              <input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  setSelectedHint(null);
                }}
                placeholder="nama@instansi.sch.id"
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
                ref={passwordInputRef}
                id="password"
                type={showPassword ? "text" : "password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-stone-200 bg-stone-50/40 py-2.5 pl-10 pr-10 text-sm text-stone-900 outline-none transition focus:border-emerald-700 focus:bg-white focus:ring-2 focus:ring-emerald-100"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-stone-400 hover:text-stone-700"
                aria-label={showPassword ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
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

          {(loadingAccounts || accounts.length > 0) && (
            <div className="space-y-2.5 border-t border-stone-100 pt-4">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                  Akun Terdaftar
                </p>
                {institutionOptions.length > 1 && (
                  <select
                    value={institutionFilter}
                    onChange={(e) => setInstitutionFilter(e.target.value)}
                    aria-label="Filter Sekolah atau Kampus"
                    className="max-w-[190px] rounded-lg border border-stone-200 bg-stone-50 px-2 py-1 text-[11px] font-medium text-stone-700 outline-none focus:border-emerald-700"
                  >
                    <option value="">Semua Sekolah &amp; Kampus</option>
                    {institutionOptions.map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {loadingAccounts ? (
                <div className="flex items-center gap-2 rounded-xl border border-stone-200 bg-stone-50/70 px-3.5 py-2.5 text-xs text-stone-500">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-emerald-700" />
                  Memuat daftar akun terbaru...
                </div>
              ) : (
                <div className="grid max-h-60 grid-cols-1 gap-2 overflow-y-auto pr-0.5">
                  {filteredAccounts.map((acc) => {
                    const isSelected = email.trim().toLowerCase() === acc.email.toLowerCase();
                    return (
                      <button
                        key={acc.email}
                        type="button"
                        disabled={submitting}
                        onClick={() => handleSelectAccount(acc)}
                        className={`flex items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-left transition ${
                          isSelected
                            ? "border-emerald-400 bg-emerald-50/70"
                            : "border-stone-200 bg-stone-50/70 hover:border-emerald-300 hover:bg-emerald-50/50"
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="truncate text-xs font-semibold text-stone-800">
                              {acc.group_label}
                            </p>
                            <span className="rounded-full bg-emerald-100/80 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                              {acc.institution_name}
                            </span>
                          </div>
                          <p className="truncate text-[11px] font-medium text-stone-600">
                            {acc.full_name}
                          </p>
                          <p className="truncate text-[11px] text-stone-400">{acc.email}</p>
                        </div>
                        <span className="shrink-0 rounded-lg bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-800 ring-1 ring-stone-200">
                          {isSelected ? "Terpilih" : "Pilih"}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </form>
      </div>
    </main>
  );
}
