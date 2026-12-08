"use client";

import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileAudio2,
  Loader2,
  MessageSquareQuote,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { StudentInfo, StudentProgressItem, resolveStorageUrl } from "@/lib/api";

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
  const attentionCount = cards.filter(
    (c) => c.ambiguous_entity || c.mentioned_in_report === false,
  ).length;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900">
            Split-Screen Verifier Laporan Mentoring (NLP)
          </h3>
          <p className="text-[11px] text-slate-500">
            Periksa transkrip suara/teks di kiri dan verifikasi kartu progres tiap siswa di kanan.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {attentionCount > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-1 text-[11px] font-semibold text-amber-800">
              <AlertTriangle className="h-3.5 w-3.5" />
              {attentionCount} kartu perlu cek
            </span>
          )}
          <button
            type="button"
            disabled={isVerifying || cards.length === 0}
            onClick={onConfirmSave}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-emerald-800 disabled:opacity-60"
          >
            {isVerifying ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <CheckCircle2 className="h-3.5 w-3.5" />
            )}
            Konfirmasi &amp; Simpan
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Panel Kiri: Audio Asli & Transkrip Editable */}
        <div className="flex flex-col space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5 lg:col-span-5">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-800">
              <FileAudio2 className="h-4 w-4 text-emerald-700" />
              Audio &amp; Transkrip Sesi
            </span>
            {reportStatus && (
              <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600 ring-1 ring-slate-200">
                {reportStatus}
              </span>
            )}
          </div>

          {resolvedAudioSrc ? (
            <div className="rounded-lg border border-slate-200 bg-white p-2.5">
              <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Rekaman Suara Asli
              </p>
              <audio controls src={resolvedAudioSrc} className="h-9 w-full" />
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 bg-white px-3 py-2 text-[11px] text-slate-400">
              Laporan dikirim dalam mode teks (tanpa lampiran audio).
            </div>
          )}

          {sessionSummary && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-2.5">
              <p className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-emerald-800">
                <Sparkles className="h-3 w-3" />
                Ringkasan Sesi AI
              </p>
              <p className="mt-1 text-xs leading-relaxed text-emerald-950">{sessionSummary}</p>
            </div>
          )}

          <div className="flex flex-1 flex-col">
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Transkrip Laporan (Dapat Diedit Mentor)
            </label>
            <textarea
              rows={8}
              value={transcriptText}
              onChange={(e) => onChangeTranscript(e.target.value)}
              placeholder="Transkrip hasil Whisper atau catatan teks laporan akan muncul di sini..."
              className="w-full flex-1 rounded-lg border border-slate-300 bg-white p-2.5 text-xs leading-relaxed text-slate-800 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-100"
            />
          </div>
        </div>

        {/* Panel Kanan: Kartu Progres Tiap Siswa */}
        <div className="space-y-3 lg:col-span-7">
          {cards.map((card, idx) => {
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
                key={`${card.student_id ?? "amb"}-${idx}`}
                className={`rounded-xl border p-3.5 transition ${
                  needsHighlight
                    ? "border-amber-400 bg-amber-50/70 ring-1 ring-amber-300"
                    : "border-slate-200 bg-white"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <p className="text-sm font-bold text-slate-900">{card.student_name}</p>
                      {isAmbiguous && (
                        <span className="rounded-full bg-amber-200 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                          Nama Ambigu ({card.mentioned_name})
                        </span>
                      )}
                      {isUnmentioned && (
                        <span className="rounded-full bg-amber-200 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                          Belum Disebut di Laporan
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-500">{card.nis}</p>
                  </div>

                  <div className="flex items-center gap-1.5">
                    {isUnmentioned && (
                      <button
                        type="button"
                        onClick={() =>
                          onUpdateCard(idx, {
                            mentioned_in_report: true,
                            attendance: "hadir",
                            comprehension_score: 4,
                            sentiment: "positif",
                            attitude_notes: "Mengikuti sesi mentoring dengan baik.",
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-md border border-amber-400 bg-white px-2 py-1 text-[10px] font-semibold text-amber-900 hover:bg-amber-100"
                      >
                        <UserCheck className="h-3 w-3" />
                        Isi Cepat (Hadir • 4)
                      </button>
                    )}
                    <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600 ring-1 ring-slate-200">
                      {card.status}
                    </span>
                  </div>
                </div>

                {/* Dropdown pemilihan siswa jika nama ambigu */}
                {isAmbiguous && (
                  <div className="mt-2.5 rounded-lg border border-amber-300 bg-white p-2.5">
                    <label className="mb-1 block text-[11px] font-bold text-amber-900">
                      Pilih Siswa yang Dimaksud pada Roster:
                    </label>
                    <select
                      value={card.student_id ?? ""}
                      onChange={(e) => {
                        const chosen = roster.find((s) => s.id === e.target.value);
                        if (chosen) {
                          onUpdateCard(idx, {
                            student_id: chosen.id,
                            student_name: chosen.full_name,
                            nis: chosen.nis,
                            ambiguous_entity: false,
                          });
                        }
                      }}
                      className="w-full rounded-md border border-amber-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
                    >
                      <option value="">-- Pilih siswa kandidat --</option>
                      {dropdownStudents.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.full_name} ({s.nis})
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                {/* Kutipan bukti dari transkrip */}
                {card.evidence_quote && (
                  <div className="mt-2.5 flex items-start gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-[11px] text-slate-600">
                    <MessageSquareQuote className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-700" />
                    <span className="italic">&ldquo;{card.evidence_quote}&rdquo;</span>
                  </div>
                )}

                <div className="mt-3 grid grid-cols-3 gap-2">
                  <div>
                    <label className="mb-1 block text-[10px] font-semibold text-slate-600">
                      Kehadiran
                    </label>
                    <select
                      value={card.attendance}
                      onChange={(e) => {
                        const nextAtt = e.target.value as StudentProgressItem["attendance"];
                        onUpdateCard(idx, {
                          attendance: nextAtt,
                          comprehension_score:
                            nextAtt === "hadir" ? (card.comprehension_score ?? 4) : null,
                        });
                      }}
                      className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-xs"
                    >
                      <option value="hadir">Hadir</option>
                      <option value="izin">Izin</option>
                      <option value="sakit">Sakit</option>
                      <option value="alpa">Alpa</option>
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[10px] font-semibold text-slate-600">
                      Pemahaman (1–5)
                    </label>
                    <select
                      disabled={isAbsent}
                      value={isAbsent ? "" : (card.comprehension_score ?? 4)}
                      onChange={(e) =>
                        onUpdateCard(idx, {
                          comprehension_score: e.target.value ? Number(e.target.value) : null,
                        })
                      }
                      className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-xs disabled:bg-slate-100 disabled:text-slate-400"
                    >
                      {isAbsent ? (
                        <option value="">N/A</option>
                      ) : (
                        [1, 2, 3, 4, 5].map((n) => (
                          <option key={n} value={n}>
                            {n} / 5
                          </option>
                        ))
                      )}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[10px] font-semibold text-slate-600">
                      Sentimen
                    </label>
                    <select
                      value={card.sentiment}
                      onChange={(e) =>
                        onUpdateCard(idx, {
                          sentiment: e.target.value as StudentProgressItem["sentiment"],
                        })
                      }
                      className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-xs"
                    >
                      <option value="positif">Positif</option>
                      <option value="netral">Netral</option>
                      <option value="butuh_perhatian">Butuh Perhatian</option>
                    </select>
                  </div>
                </div>

                <div className="mt-2">
                  <label className="mb-1 block text-[10px] font-semibold text-slate-600">
                    Catatan Sikap &amp; Pemahaman
                  </label>
                  <textarea
                    rows={2}
                    value={card.attitude_notes ?? ""}
                    onChange={(e) => onUpdateCard(idx, { attitude_notes: e.target.value })}
                    className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs"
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
