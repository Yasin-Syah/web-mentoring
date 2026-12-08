import type { Metadata } from "next";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "Mentoring Islami — Sekolah Alam Purwakarta",
  description:
    "Sistem Informasi Terpadu Program Mentoring Islami Sekolah Alam Purwakarta: Mutaba'ah Yaumiyah OMR, Laporan NLP, dan Dashboard BI.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="id">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
