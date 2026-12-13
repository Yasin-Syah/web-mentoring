"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowLeft, BarChart3, ClipboardList, Leaf, LogOut, Users } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { getInstitutionTerms } from "@/lib/uiLabels";

interface AdminHeaderProps {
  userName?: string | null;
  onLogout: () => void;
}

export function AdminHeader({ userName, onLogout }: AdminHeaderProps) {
  const pathname = usePathname();
  const { user, activeInstitution } = useAuth();
  const isAnalytics = pathname.startsWith("/admin/analytics");
  const isMaster = pathname.startsWith("/admin/master");
  const isOverview = !isAnalytics && !isMaster;

  const instName = activeInstitution?.name || "Sekolah Alam Purwakarta";
  const terms = getInstitutionTerms(activeInstitution?.type);

  return (
    <header className="sticky top-0 z-30 border-b border-stone-200 bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-800 text-white shadow-sm">
              <Leaf className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-base font-bold leading-tight text-stone-900 sm:text-lg">
                  Mentoring Islami
                </h1>
                {user?.role === "master_admin" && (
                  <Link
                    href="/master"
                    className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 ring-1 ring-emerald-200 transition hover:bg-emerald-100"
                  >
                    <ArrowLeft className="h-3 w-3" />
                    Pusat Master
                  </Link>
                )}
              </div>
              <p className="text-xs text-stone-500">
                {instName}
                {userName ? ` • ${userName}` : ""}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-xs font-semibold text-stone-700 transition hover:bg-stone-100 sm:hidden"
          >
            <LogOut className="h-3.5 w-3.5" />
            Keluar
          </button>
        </div>

        <div className="flex items-center justify-between gap-2 sm:justify-end">
          <nav className="flex w-full flex-wrap items-center gap-1 rounded-xl bg-stone-100 p-1 sm:w-auto sm:flex-nowrap">
            <Link
              href="/admin"
              className={`flex flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2 text-xs font-semibold transition sm:flex-initial sm:px-3.5 sm:text-sm ${
                isOverview
                  ? "bg-white text-emerald-800 shadow-sm"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              <ClipboardList className="h-4 w-4 shrink-0" />
              Kelola Mentoring
            </Link>
            <Link
              href="/admin/master"
              className={`flex flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2 text-xs font-semibold transition sm:flex-initial sm:px-3.5 sm:text-sm ${
                isMaster
                  ? "bg-white text-emerald-800 shadow-sm"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              <Users className="h-4 w-4 shrink-0" />
              Data {terms.institutionWord}
            </Link>
            <Link
              href="/admin/analytics"
              className={`flex flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2 text-xs font-semibold transition sm:flex-initial sm:px-3.5 sm:text-sm ${
                isAnalytics
                  ? "bg-white text-emerald-800 shadow-sm"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              <BarChart3 className="h-4 w-4 shrink-0" />
              Laporan &amp; Perkembangan
            </Link>
          </nav>

          <button
            type="button"
            onClick={onLogout}
            className="hidden items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3.5 py-2 text-xs font-semibold text-stone-700 transition hover:bg-stone-50 sm:inline-flex"
          >
            <LogOut className="h-4 w-4" />
            Keluar
          </button>
        </div>
      </div>
    </header>
  );
}
