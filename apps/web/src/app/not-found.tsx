import Link from "next/link";
import { ArrowLeft, Trees } from "lucide-react";

export default function NotFound() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-[#FAF8F5] px-4">
      <div className="w-full max-w-md rounded-2xl border border-stone-200 bg-white p-7 text-center shadow-sm">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-800">
          <Trees className="h-6 w-6" />
        </div>
        <h1 className="text-lg font-bold text-stone-900">Halaman Tidak Ditemukan</h1>
        <p className="mt-1.5 text-xs leading-relaxed text-stone-500">
          Alamat yang Anda tuju belum tersedia atau telah dipindahkan. Silakan kembali ke beranda portal mentoring.
        </p>
        <Link
          href="/"
          className="mt-5 inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-emerald-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Kembali ke Beranda
        </Link>
      </div>
    </main>
  );
}

