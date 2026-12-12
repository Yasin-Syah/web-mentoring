import type { Metadata } from "next";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "Mentoring Islami — Sekolah Alam Purwakarta",
  description:
    "Sistem Pendampingan & Pemantauan Mentoring Islami Sekolah Alam Purwakarta untuk catatan amalan siswa, laporan pembinaan, dan perkembangan pekanan.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="id">
      <body className="min-h-screen bg-[#FAF8F5] text-stone-900 antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
