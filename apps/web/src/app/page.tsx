"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { fetchWeeks } from "@/lib/api";

const DEFAULT_WEEK_ID = "44444444-4444-4444-8444-444444444401";

export default function HomePage() {
  const { user, isLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    if (user.role === "master_admin") {
      router.replace("/master");
      return;
    }
    if (user.role === "admin_sekolah") {
      router.replace("/admin");
      return;
    }
    if (user.role === "wali_siswa") {
      router.replace("/mutabaah");
      return;
    }
    fetchWeeks()
      .then((weeks) => router.replace(`/mentor/sesi/${weeks[0]?.id ?? DEFAULT_WEEK_ID}`))
      .catch(() => router.replace(`/mentor/sesi/${DEFAULT_WEEK_ID}`));
  }, [user, isLoading, router]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#FAF8F5] px-4">
      <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white px-6 py-4 shadow-sm">
        <Loader2 className="h-5 w-5 animate-spin text-emerald-700" />
        <span className="text-sm font-medium text-stone-700">Menyiapkan ruang mentoring...</span>
      </div>
    </main>
  );
}
