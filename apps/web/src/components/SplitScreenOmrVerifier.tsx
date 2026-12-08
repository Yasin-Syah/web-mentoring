"use client";

import React, { useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, ImageIcon, Loader2, Maximize2, Minimize2 } from "lucide-react";
import { CellStatus, OmrLayoutConfig, YaumiyahCellItem, resolveStorageUrl } from "@/lib/api";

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

  const cellMap = useMemo(() => {
    const map = new Map<string, YaumiyahCellItem>();
    for (const c of cells) {
      map.set(`${c.item_code}:${c.day_index}`, c);
    }
    return map;
  }, [cells]);

  const ambiguousCount = useMemo(
    () =>
      cells.filter(
        (c) => c.final_status === "ambiguous" || (c.ai_confidence > 0 && c.ai_confidence < 0.85),
      ).length,
    [cells],
  );

  const resolvedImgUrl = resolveStorageUrl(warpedImageUrl);

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900">
            Split-Screen Verifier OMR ({layout.layout_version})
          </h3>
          <p className="text-[11px] text-slate-500">
            Bandingkan lembar hasil pelurusan ArUco di kiri dengan grid 10x7 di kanan. Ketuk sel untuk koreksi.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {ambiguousCount > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-1 text-[11px] font-semibold text-amber-800">
              <AlertTriangle className="h-3.5 w-3.5" />
              {ambiguousCount} sel perlu perhatian
            </span>
          )}
          {submissionId && (
            <button
              type="button"
              disabled={isVerifying}
              onClick={onConfirmSave}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-emerald-800 disabled:opacity-60"
            >
              {isVerifying ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" />
              )}
              Konfirmasi & Simpan
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Panel Kiri: Hasil Pelurusan ArUco */}
        <div className="flex flex-col rounded-xl border border-slate-200 bg-slate-50 p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-700">
              Lembar Terkalibrasi (ArUco 1240×1754)
            </span>
            {resolvedImgUrl && (
              <button
                type="button"
                onClick={() => setZoomed((z) => !z)}
                className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-slate-100"
              >
                {zoomed ? <Minimize2 className="h-3 w-3" /> : <Maximize2 className="h-3 w-3" />}
                {zoomed ? "Perkecil" : "Perbesar"}
              </button>
            )}
          </div>

          {resolvedImgUrl ? (
            <div className="max-h-[540px] overflow-auto rounded-lg border border-slate-200 bg-white">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={resolvedImgUrl}
                alt="Hasil pelurusan ArUco OMR"
                className={zoomed ? "w-[150%] max-w-none" : "h-auto w-full object-contain"}
              />
            </div>
          ) : (
            <div className="flex min-h-[320px] flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center">
              <ImageIcon className="mb-2 h-8 w-8 text-slate-300" />
              <p className="text-xs font-medium text-slate-500">
                Belum ada gambar hasil pelurusan ArUco untuk siswa ini.
              </p>
              <p className="mt-1 text-[11px] text-slate-400">
                Unggah foto lembar amalan di atas untuk menjalankan pipeline CV.
              </p>
            </div>
          )}
        </div>

        {/* Panel Kanan: Grid Interaktif 10x7 */}
        <div className="flex flex-col rounded-xl border border-slate-200 bg-white p-3">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-700">Grid Interaktif 10×7</span>
            <div className="flex items-center gap-2 text-[10px] font-medium">
              <span className="inline-flex items-center gap-1 rounded bg-emerald-600 px-1.5 py-0.5 text-white">
                ✓ Done
              </span>
              <span className="inline-flex items-center gap-1 rounded bg-slate-200 px-1.5 py-0.5 text-slate-700">
                ✕ Missed
              </span>
              <span className="inline-flex items-center gap-1 rounded bg-amber-200 px-1.5 py-0.5 text-amber-900">
                ? Ambigu / &lt;85%
              </span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[420px] border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50">
                  <th className="p-2 text-left font-semibold text-slate-700">Amalan</th>
                  {layout.grid.days.map((day) => (
                    <th key={day} className="p-1.5 text-center font-semibold text-slate-700">
                      {day}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {layout.grid.items.map((item) => (
                  <tr key={item.code}>
                    <td className="p-1.5 font-medium text-slate-800">{item.label}</td>
                    {layout.grid.days.map((_, idx) => {
                      const dayIndex = idx + 1;
                      const cell = cellMap.get(`${item.code}:${dayIndex}`);
                      const status: CellStatus = cell?.final_status ?? "missed";
                      const lowConfidence =
                        cell !== undefined && cell.ai_confidence > 0 && cell.ai_confidence < 0.85;
                      const isAmbiguousHighlight =
                        status === "ambiguous" || (lowConfidence && status === cell?.ai_status);

                      let cls = "bg-slate-200 text-slate-700 border-slate-300";
                      let symbol = "✕";
                      if (isAmbiguousHighlight) {
                        cls =
                          "bg-amber-200 text-amber-900 border-amber-500 ring-2 ring-amber-400 animate-pulse";
                        symbol = status === "done" ? "✓?" : status === "missed" ? "✕?" : "?";
                      } else if (status === "done") {
                        cls = "bg-emerald-600 text-white border-emerald-700";
                        symbol = "✓";
                      }

                      const confPct = cell ? `${Math.round(cell.ai_confidence * 100)}%` : "-";
                      return (
                        <td key={dayIndex} className="p-1 text-center">
                          <button
                            type="button"
                            onClick={() => onToggleCell(item.code, dayIndex)}
                            className={`h-8 w-8 rounded-md border text-xs font-bold transition ${cls}`}
                            title={`${item.label} • Hari ${dayIndex} • ${status} (conf: ${confPct})`}
                          >
                            {symbol}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {jobStatus && (
            <p className="mt-2 text-right text-[11px] text-slate-400">
              Status sinkronisasi: <span className="font-semibold text-slate-600">{jobStatus}</span>
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
