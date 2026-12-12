"use client";

import React, { useMemo } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileAudio2,
  Loader2,
  MessageSquareQuote,
  Sparkles,
  Star,
  UserCheck,
} from "lucide-react";
import { StudentInfo, StudentProgressItem, resolveStorageUrl } from "@/lib/api";
import {
  COMPREHENSION_SCALE_LABELS,
  getComprehensionLabel,
  getJobStatusBadgeClass,
  getJobStatusLabel,
} from "@/lib/uiLabels";

interface SplitScreenNlpVerifierProps {
  roster: StudentInfo[];
  audioFileUrl: string | null;
  localAudioPreviewUrl: string | null;
  transcriptText: string;
  sessionSummary: string | null;
  cards: StudentProgressItem[];
  reportStatus: string | null;
  isVerifying: boolean;
  onChangeTranscript: (val: string) => void;
  onUpdateCard: (index: number, patch: Partial<StudentProgressItem>) => void;
  onConfirmSave: () => void;
}

export function SplitScreenNlpVerifier({
  roster,
  audioFileUrl,
  localAudioPreviewUrl,
  transcriptText,
  sessionSummary,
  cards,
  reportStatus,
  isVerifying,
  onChangeTranscript,
  onUpdateCard,
  onConfirmSave,
}: SplitScreenNlpVerifierProps) {
  const resolvedAudioSrc = resolveStorageUrl(audioFileUrl) || localAudioPreviewUrl;

  const sortedCards = useMemo(() => {
    return cards
      .map((card, origIndex) => ({ card, origIndex }))
      .sort((a, b) => {
        const aNeed = a.card.ambiguous_entity || a.card.mentioned_in_report === false ? 0 : 1;
        const bNeed = b.card.ambiguous_entity || b.card.mentioned_in_report === false ? 0 : 1;
        if (aNeed !== bNeed) return aNeed - bNeed;
        return a.origIndex - b.origIndex;
      });
  }, [cards]);

  const attentionCount = cards.filter(
    (c) => c.ambiguous_entity || c.mentioned_in_report === false,
  ).length;

  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="mb-4 flex flex-col gap-3 border-b border-stone-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="text-base font-bold text-stone-900">
            Cek Ringkasan Laporan per Siswa
          </h3>
          <p className="mt-0.5 text-xs text-stone-500">
            Dengarkan rekaman atau perbaiki catatan di kiri, lalu cek detail perkembangan tiap siswa di kanan.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {attentionCount > 0 && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-900 ring-1 ring-amber-300">
              <AlertTriangle className="h-3.5 w-3.5" />
              {attentionCount} siswa perlu dilengkapi
            </span>
          )}
          <button
            type="button"
            disabled={isVerifying || cards.length === 0}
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
        </div>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Panel Kiri: Rekaman & Catatan Laporan */}
        <div className="flex flex-col space-y-3.5 rounded-2xl border border-stone-200 bg-stone-50/70 p-4 lg:col-span-5">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-2 text-xs font-bold text-stone-800">
              <FileAudio2 className="h-4 w-4 text-emerald-700" />
              Rekaman &amp; Catatan Laporan
            </span>
            {reportStatus && (
              <span
                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${getJobStatusBadgeClass(reportStatus)}`}
              >
                {getJobStatusLabel(reportStatus)}
              </span>
            )}
          </div>

          {resolvedAudioSrc ? (
            <div className="rounded-xl border border-stone-200 bg-white p-3">
              <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                Rekaman Suara Anda
              </p>
              <audio controls src={resolvedAudioSrc} className="h-10 w-full" />
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-stone-300 bg-white px-3.5 py-3 text-xs text-stone-500">
              Laporan ini dikirim dalam bentuk catatan tertulis.
            </div>
          )}

          {sessionSummary && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3">
              <p className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-emerald-800">
                <Sparkles className="h-3.5 w-3.5" />
                Ringkasan Sesi
              </p>
              <p className="mt-1 text-xs leading-relaxed text-emerald-950">{sessionSummary}</p>
            </div>
          )}

          <div className="flex flex-1 flex-col">
            <label className="mb-1.5 block text-xs font-semibold text-stone-700">
              Catatan Laporan (Bisa Diedit)
            </label>
            <textarea
              rows={8}
              value={transcriptText}
              onChange={(e) => onChangeTranscript(e.target.value)}
              placeholder="Hasil tulisan dari rekaman suara atau ketikan laporan Anda akan tampil di sini..."
              className="w-full flex-1 rounded-xl border border-stone-200 bg-white p-3 text-xs leading-relaxed text-stone-800 outline-none transition focus:border-emerald-700 focus:ring-2 focus:ring-emerald-100"
            />
          </div>
        </div>

        {/* Panel Kanan: Kartu Progres Siswa (diurutkan: yang perlu dicek muncul paling atas) */}
        <div className="space-y-3.5 lg:col-span-7">
          {sortedCards.map(({ card, origIndex }) => {
            const isAmbiguous = Boolean(card.ambiguous_entity);
            const isUnmentioned = card.mentioned_in_report === false;
            const needsHighlight = isAmbiguous || isUnmentioned;
            const isAbsent = card.attendance !== "hadir";

            const candidateIds = card.candidate_student_ids ?? [];
            const dropdownStudents =
              candidateIds.length > 0
                ? roster.filter((s) => candidateIds.includes(s.id))
                : roster;

            return (
              <div
                key={`${card.student_id ?? "amb"}-${origIndex}`}
                className={`rounded-2xl border p-4 transition ${
                  needsHighlight
                    ? "border-amber-300 bg-amber-50/70 ring-1 ring-amber-200"
                    : "border-stone-200 bg-white"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-bold text-stone-900">{card.student_name}</p>
                      {isAmbiguous && (
                        <span className="rounded-full bg-amber-200 px-2.5 py-0.5 text-[11px] font-bold text-amber-950">
                          Nama serupa — mohon pilih siswa
                          {card.mentioned_name ? ` ("${card.mentioned_name}")` : ""}
                        </span>
                      )}
                      {isUnmentioned && (
                        <span className="rounded-full bg-amber-200 px-2.5 py-0.5 text-[11px] font-bold text-amber-950">
                          Belum disebut di rekaman — lengkapi jika perlu
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-stone-500">{card.nis}</p>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    {isUnmentioned && (
                      <button
                        type="button"
                        onClick={() =>
                          onUpdateCard(origIndex, {
                            mentioned_in_report: true,
                            attendance: "hadir",
                            comprehension_score: 4,
                            sentiment: "positif",
                            attitude_notes: "Mengikuti kegiatan mentoring dengan baik.",
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-xl border border-amber-400 bg-white px-2.5 py-1.5 text-xs font-semibold text-amber-900 transition hover:bg-amber-100"
                      >
                        <UserCheck className="h-3.5 w-3.5" />
                        Tandai Hadir &amp; Baik
                      </button>
                    )}
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${getJobStatusBadgeClass(card.status)}`}
                    >
                      {getJobStatusLabel(card.status)}
                    </span>
                  </div>
                </div>

                {/* Pilihan nama siswa jika terdeteksi serupa */}
                {isAmbiguous && (
                  <div className="mt-3 rounded-xl border border-amber-300 bg-white p-3">
                    <label className="mb-1.5 block text-xs font-bold text-amber-900">
                      Siapa siswa yang dimaksud?
                    </label>
                    <select
                      value={card.student_id ?? ""}
                      onChange={(e) => {
                        const chosen = roster.find((s) => s.id === e.target.value);
                        if (chosen) {
                          onUpdateCard(origIndex, {
                            student_id: chosen.id,
                            student_name: chosen.full_name,
                            nis: chosen.nis,
                            ambiguous_entity: false,
                          });
                        }
                      }}
                      className="w-full rounded-xl border border-amber-300 bg-white px-3 py-2 text-xs font-medium text-stone-800 outline-none focus:border-emerald-700"
                    >
                      <option value="">-- Pilih nama siswa --</option>
                      {dropdownStudents.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.full_name} ({s.nis})
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                {/* Kutipan bukti dari rekaman mentor */}
                {card.evidence_quote && (
                  <div className="mt-3 rounded-xl border border-stone-200 bg-stone-50 px-3 py-2.5 text-xs text-stone-700">
                    <div className="flex items-start gap-2">
                      <MessageSquareQuote className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
                      <div>
                        <p className="text-[11px] font-semibold text-stone-500">
                          Dari rekaman Anda:
                        </p>
                        <p className="mt-0.5 italic text-stone-800">
                          &ldquo;{card.evidence_quote}&rdquo;
                        </p>
                      </div>
                    </div>
                  </div>
                )}

                <div className="mt-3.5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-stone-600">
                      Kehadiran
                    </label>
                    <select
                      value={card.attendance}
                      onChange={(e) => {
                        const nextAtt = e.target.value as StudentProgressItem["attendance"];
                        onUpdateCard(origIndex, {
                          attendance: nextAtt,
                          comprehension_score:
                            nextAtt === "hadir" ? (card.comprehension_score ?? 4) : null,
                        });
                      }}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-medium text-stone-800 outline-none focus:border-emerald-700"
                    >
                      <option value="hadir">Hadir</option>
                      <option value="izin">Izin</option>
                      <option value="sakit">Sakit</option>
                      <option value="alpa">Tanpa Keterangan</option>
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-stone-600">
                      Suasana &amp; Sikap
                    </label>
                    <select
                      value={card.sentiment}
                      onChange={(e) =>
                        onUpdateCard(origIndex, {
                          sentiment: e.target.value as StudentProgressItem["sentiment"],
                        })
                      }
                      className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-medium text-stone-800 outline-none focus:border-emerald-700"
                    >
                      <option value="positif">Semangat &amp; Positif</option>
                      <option value="netral">Cukup Baik</option>
                      <option value="butuh_perhatian">Perlu Pendampingan</option>
                    </select>
                  </div>
                </div>

                {/* Penilaian pemahaman interaktif 1–5 */}
                <div className="mt-3">
                  <div className="mb-1.5 flex items-center justify-between">
                    <label className="text-xs font-semibold text-stone-600">
                      Pemahaman Materi (1–5)
                    </label>
                    <span className="text-[11px] font-semibold text-emerald-800">
                      {isAbsent
                        ? "Tidak dinilai (tidak hadir)"
                        : `${card.comprehension_score ?? 4} — ${getComprehensionLabel(card.comprehension_score ?? 4)}`}
                    </span>
                  </div>
                  <div className="grid grid-cols-5 gap-1.5">
                    {[1, 2, 3, 4, 5].map((score) => {
                      const active = !isAbsent && (card.comprehension_score ?? 4) === score;
                      return (
                        <button
                          key={score}
                          type="button"
                          disabled={isAbsent}
                          onClick={() =>
                            onUpdateCard(origIndex, { comprehension_score: score })
                          }
                          title={`${score}: ${COMPREHENSION_SCALE_LABELS[score]}`}
                          className={`flex h-9 items-center justify-center gap-1 rounded-xl border text-xs font-bold transition disabled:cursor-not-allowed disabled:bg-stone-100 disabled:text-stone-400 ${
                            active
                              ? "border-emerald-700 bg-emerald-700 text-white shadow-sm"
                              : "border-stone-200 bg-white text-stone-700 hover:border-emerald-300 hover:bg-emerald-50/60"
                          }`}
                        >
                          <Star
                            className={`h-3.5 w-3.5 ${
                              active ? "fill-amber-300 text-amber-300" : "text-stone-400"
                            }`}
                          />
                          {score}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="mt-3">
                  <label className="mb-1 block text-xs font-semibold text-stone-600">
                    Catatan Sikap &amp; Perkembangan
                  </label>
                  <textarea
                    rows={2}
                    value={card.attitude_notes ?? ""}
                    onChange={(e) => onUpdateCard(origIndex, { attitude_notes: e.target.value })}
                    placeholder="Tulis catatan singkat untuk perkembangan siswa..."
                    className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs text-stone-800 outline-none focus:border-emerald-700"
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
