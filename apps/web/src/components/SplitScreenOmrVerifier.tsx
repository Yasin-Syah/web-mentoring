"use client";

import React, { useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  ImageIcon,
  Loader2,
  Maximize2,
  Minimize2,
} from "lucide-react";
import { CellStatus, OmrLayoutConfig, YaumiyahCellItem, resolveStorageUrl } from "@/lib/api";
import {
  getCellStatusLabel,
  getJobStatusBadgeClass,
  getJobStatusLabel,
} from "@/lib/uiLabels";

interface SplitScreenOmrVerifierProps {
  layout: OmrLayoutConfig;
  cells: YaumiyahCellItem[];
  warpedImageUrl: string | null;
  submissionId: string | null;
  jobStatus: string | null;
  isVerifying: boolean;
  onToggleCell: (itemCode: string, dayIndex: number) => void;
  onConfirmSave: () => void;
}

export function SplitScreenOmrVerifier({
  layout,
  cells,
  warpedImageUrl,
  submissionId,
  jobStatus,
  isVerifying,
  onToggleCell,
  onConfirmSave,
}: SplitScreenOmrVerifierProps) {
  const [zoomed, setZoomed] = useState(false);
  const [showPhotoOnMobile, setShowPhotoOnMobile] = useState(false);

  const cellMap = useMemo(() => {
    const map = new Map<string, YaumiyahCellItem>();
    for (const c of cells) {
      map.set(`${c.item_code}:${c.day_index}`, c);
    }
    return map;
  }, [cells]);

  const { clearCount, ambiguousCount } = useMemo(() => {
    let unclear = 0;
    for (const c of cells) {
      const lowConf = c.ai_confidence > 0 && c.ai_confidence < 0.85 && c.final_status === c.ai_status;
      if (c.final_status === "ambiguous" || lowConf) {
        unclear += 1;
      }
    }
    return {
      clearCount: Math.max(0, cells.length - unclear),
      ambiguousCount: unclear,
    };
  }, [cells]);

  const resolvedImgUrl = resolveStorageUrl(warpedImageUrl);

  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="mb-4 flex flex-col gap-3 border-b border-stone-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="text-base font-bold text-stone-900">
            Cek Hasil Pembacaan Lembar Amalan
          </h3>
          {cells.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800 ring-1 ring-emerald-200">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {clearCount} kotak terbaca jelas
              </span>
              {ambiguousCount > 0 && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-900 ring-1 ring-amber-300">
                  <AlertCircle className="h-3.5 w-3.5" />
                  {ambiguousCount} kotak perlu dicek mentor
                </span>
              )}
              {jobStatus && (
                <span
                  className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${getJobStatusBadgeClass(jobStatus)}`}
                >
                  {getJobStatusLabel(jobStatus)}
                </span>
              )}
            </div>
          ) : (
            <p className="mt-1 text-xs text-stone-500">
              Unggah foto lembar amalan di atas untuk membaca centang ibadah harian siswa secara otomatis.
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {resolvedImgUrl && (
            <button
              type="button"
              onClick={() => setShowPhotoOnMobile((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2.5 text-xs font-semibold text-stone-700 transition hover:bg-stone-100 lg:hidden"
            >
              <ImageIcon className="h-4 w-4 text-emerald-800" />
              {showPhotoOnMobile ? "Tutup Foto Asli" : "Lihat Foto Asli"}
              {showPhotoOnMobile ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
            </button>
          )}

          {submissionId && (
            <button
              type="button"
              disabled={isVerifying}
              onClick={onConfirmSave}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60 sm:flex-initial sm:text-sm"
            >
              {isVerifying ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <CheckCircle2 className="h-4 w-4" />
              )}
              Konfirmasi &amp; Simpan
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Panel Kiri: Foto Lembar Asli (collapsible di layar HP) */}
        <div
          className={`${showPhotoOnMobile ? "flex" : "hidden lg:flex"} flex-col rounded-2xl border border-stone-200 bg-stone-50/70 p-3.5`}
        >
          <div className="mb-2.5 flex items-center justify-between">
            <span className="text-xs font-bold text-stone-800">Foto Lembar Asli</span>
            {resolvedImgUrl && (
              <button
                type="button"
                onClick={() => setZoomed((z) => !z)}
                className="inline-flex items-center gap-1 rounded-lg border border-stone-200 bg-white px-2.5 py-1 text-xs font-medium text-stone-700 transition hover:bg-stone-100"
              >
                {zoomed ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
                {zoomed ? "Perkecil" : "Perbesar"}
              </button>
            )}
          </div>

          {resolvedImgUrl ? (
            <div className="max-h-[540px] overflow-auto rounded-xl border border-stone-200 bg-white">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={resolvedImgUrl}
                alt="Foto lembar amalan siswa"
                className={zoomed ? "w-[150%] max-w-none" : "h-auto w-full object-contain"}
              />
            </div>
          ) : (
            <div className="flex min-h-[280px] flex-col items-center justify-center rounded-xl border border-dashed border-stone-300 bg-white p-6 text-center">
              <ImageIcon className="mb-2.5 h-9 w-9 text-stone-300" />
              <p className="text-xs font-semibold text-stone-600">
                Belum ada foto lembar amalan untuk siswa ini.
              </p>
              <p className="mt-1 max-w-xs text-[11px] leading-relaxed text-stone-400">
                Silakan ambil atau pilih foto lembar mutaba&apos;ah di bagian atas agar kotak amalan terbaca.
              </p>
            </div>
          )}
        </div>

        {/* Panel Kanan: Grid Amalan Interaktif */}
        <div className="flex flex-col rounded-2xl border border-stone-200 bg-white p-3.5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-bold text-stone-800">
              Hasil Pembacaan — Klik kotak jika perlu koreksi
            </span>
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-medium">
              <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-2 py-0.5 text-white">
                ✓ Terlaksana
              </span>
              <span className="inline-flex items-center gap-1 rounded-lg bg-stone-200 px-2 py-0.5 text-stone-700">
                ✕ Belum
              </span>
              <span className="inline-flex items-center gap-1 rounded-lg border border-amber-400 bg-amber-100 px-2 py-0.5 text-amber-900">
                <HelpCircle className="h-3 w-3 text-amber-700" />
                Perlu dicek
              </span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[440px] border-collapse text-xs">
              <thead>
                <tr className="border-b border-stone-200 bg-stone-50">
                  <th className="p-2 text-left font-semibold text-stone-700">Amalan Harian</th>
                  {layout.grid.days.map((day) => (
                    <th key={day} className="p-1.5 text-center font-semibold text-stone-700">
                      {day}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {layout.grid.items.map((item) => (
                  <tr key={item.code} className="hover:bg-stone-50/50">
                    <td className="p-2 font-medium text-stone-800">{item.label}</td>
                    {layout.grid.days.map((dayLabel, idx) => {
                      const dayIndex = idx + 1;
                      const cell = cellMap.get(`${item.code}:${dayIndex}`);
                      const status: CellStatus = cell?.final_status ?? "missed";
                      const lowConfidence =
                        cell !== undefined && cell.ai_confidence > 0 && cell.ai_confidence < 0.85;
                      const isAmbiguousHighlight =
                        status === "ambiguous" || (lowConfidence && status === cell?.ai_status);

                      let cls = "bg-stone-100 text-stone-600 border-stone-300 hover:bg-stone-200";
                      if (isAmbiguousHighlight) {
                        cls =
                          "bg-amber-100 text-amber-900 border-amber-500 ring-2 ring-amber-300 hover:bg-amber-200";
                      } else if (status === "done") {
                        cls = "bg-emerald-700 text-white border-emerald-800 hover:bg-emerald-800";
                      }

                      return (
                        <td key={dayIndex} className="p-1 text-center">
                          <button
                            type="button"
                            onClick={() => onToggleCell(item.code, dayIndex)}
                            className={`inline-flex h-9 w-9 items-center justify-center rounded-xl border text-xs font-bold transition ${cls}`}
                            title={`${item.label} • ${dayLabel} • ${getCellStatusLabel(
                              isAmbiguousHighlight ? "ambiguous" : status,
                            )}`}
                          >
                            {isAmbiguousHighlight ? (
                              <HelpCircle className="h-4 w-4 text-amber-700" />
                            ) : status === "done" ? (
                              "✓"
                            ) : (
                              "✕"
                            )}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
