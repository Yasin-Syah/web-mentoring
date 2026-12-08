"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  BookOpen,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  Loader2,
  LogOut,
  Mic,
  Pause,
  Play,
  RotateCcw,
  Send,
  Square,
  Trees,
  Upload,
} from "lucide-react";
import {
  AcademicWeek,
  CellStatus,
  MentorSessionDetail,
  OmrLayoutConfig,
  StudentProgressItem,
  YaumiyahCellItem,
  fetchJobStatus,
  fetchMentorSession,
  fetchOmrLayout,
  fetchWeeks,
  saveMentorAttendance,
  submitNlpJob,
  submitOmrJob,
  verifyNlpSession,
  verifyOmrSubmission,
} from "@/lib/api";
import { SplitScreenNlpVerifier } from "@/components/SplitScreenNlpVerifier";
import { SplitScreenOmrVerifier } from "@/components/SplitScreenOmrVerifier";
import { clearOfflineDraft, loadOfflineDraft, saveOfflineDraft } from "@/lib/offlineDrafts";
import { useAuth } from "@/lib/auth";

type TabKey = "materi" | "omr" | "nlp";

const CELL_CYCLE: Record<CellStatus, CellStatus> = {
  done: "missed",
  missed: "ambiguous",
  ambiguous: "done",
};

export default function MentorSessionPage() {
  const params = useParams<{ weekId: string }>();
  const weekId = params.weekId;
  const router = useRouter();
  const { user, isLoading, logout } = useAuth();

  const [activeTab, setActiveTab] = useState<TabKey>("materi");
  const [weeks, setWeeks] = useState<AcademicWeek[]>([]);
  const [sessionData, setSessionData] = useState<MentorSessionDetail | null>(null);
  const [omrLayout, setOmrLayout] = useState<OmrLayoutConfig | null>(null);
  const [loadingPage, setLoadingPage] = useState(true);
  const [bannerMsg, setBannerMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Tab 1: Attendance
  const [mentorPresent, setMentorPresent] = useState(true);
  const [locationNote, setLocationNote] = useState("");
  const [savingAttendance, setSavingAttendance] = useState(false);

  // Tab 2: OMR Scan
  const [selectedStudentId, setSelectedStudentId] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [omrJobId, setOmrJobId] = useState<string | null>(null);
  const [omrJobStatus, setOmrJobStatus] = useState<string | null>(null);
  const [activeSubmissionId, setActiveSubmissionId] = useState<string | null>(null);
  const [warpedImageUrl, setWarpedImageUrl] = useState<string | null>(null);
  const [gridCells, setGridCells] = useState<YaumiyahCellItem[]>([]);
  const [verifyingOmr, setVerifyingOmr] = useState(false);

  // Tab 3: NLP Audio / Text
  const [nlpInputMode, setNlpInputMode] = useState<"audio" | "text">("audio");
  const [reportText, setReportText] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioPreviewUrl, setAudioPreviewUrl] = useState<string | null>(null);
  const [remoteAudioUrl, setRemoteAudioUrl] = useState<string | null>(null);
  const [offlineDraftNotice, setOfflineDraftNotice] = useState<string | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<BlobPart[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const [nlpJobId, setNlpJobId] = useState<string | null>(null);
  const [nlpJobStatus, setNlpJobStatus] = useState<string | null>(null);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [transcriptText, setTranscriptText] = useState("");
  const [sessionSummary, setSessionSummary] = useState<string | null>(null);
  const [progressCards, setProgressCards] = useState<StudentProgressItem[]>([]);
  const [verifyingNlp, setVerifyingNlp] = useState(false);

  const loadSession = useCallback(async () => {
    if (!weekId) return;
    setLoadingPage(true);
    setErrorMsg(null);
    try {
      const [wList, detail, layout] = await Promise.all([
        fetchWeeks(),
        fetchMentorSession(weekId),
        fetchOmrLayout(),
      ]);
      setWeeks(wList);
      setSessionData(detail);
      setOmrLayout(layout);
      setMentorPresent(detail.mentor_present);
      setLocationNote(detail.location_note || "");
      setActiveSessionId(detail.session_id);
      setRemoteAudioUrl(detail.audio_file_url ?? null);
      setTranscriptText(detail.transcript_text ?? "");
      setSessionSummary(detail.session_summary ?? null);
      setNlpJobStatus(detail.report_status !== "not_submitted" ? detail.report_status : null);
      setProgressCards(detail.student_progress);

      const draft = await loadOfflineDraft(weekId);
      if (draft && (draft.text || draft.audioBlob)) {
        if (draft.text) setReportText((prev) => prev || draft.text);
        if (draft.audioBlob) {
          setAudioBlob((prev) => prev ?? draft.audioBlob);
          setAudioPreviewUrl((prev) => prev ?? URL.createObjectURL(draft.audioBlob!));
        }
        setOfflineDraftNotice("Draf rekaman/teks lokal dipulihkan dari IndexedDB.");
      }

      const firstStudentId = detail.group.students[0]?.id ?? "";
      setSelectedStudentId((prev) => prev || firstStudentId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal memuat data sesi mentor");
    } finally {
      setLoadingPage(false);
    }
  }, [weekId]);

  useEffect(() => {
    if (isLoading) return;
    if (!user) {
      router.replace("/login");
      return;
    }
    loadSession();
  }, [isLoading, user, router, loadSession]);

  // Sync displayed OMR grid when student changes or sessionData updates
  useEffect(() => {
    if (!sessionData || !selectedStudentId) return;
    const sub = sessionData.submissions.find((s) => s.student_id === selectedStudentId);
    if (sub) {
      setActiveSubmissionId(sub.id);
      setWarpedImageUrl(sub.warped_image_url ?? null);
      setGridCells(sub.cells);
    } else if (omrLayout) {
      setActiveSubmissionId(null);
      setWarpedImageUrl(null);
      const emptyCells: YaumiyahCellItem[] = [];
      for (const item of omrLayout.grid.items) {
        omrLayout.grid.days.forEach((dayLabel, idx) => {
          emptyCells.push({
            item_code: item.code,
            item_label: item.label,
            day_index: idx + 1,
            day_label: dayLabel,
            ai_status: "missed",
            ai_confidence: 0,
            final_status: "missed",
          });
        });
      }
      setGridCells(emptyCells);
    }
  }, [selectedStudentId, sessionData, omrLayout]);

  // Poll OMR job status
  useEffect(() => {
    if (!omrJobId) return;
    const interval = setInterval(async () => {
      try {
        const job = await fetchJobStatus(omrJobId);
        setOmrJobStatus(job.status);
        if (job.status === "needs_review" || job.status === "verified" || job.status === "failed") {
          clearInterval(interval);
          if (job.status === "needs_review" && job.result) {
            const res = job.result as {
              submission_id?: string;
              warped_image_url?: string;
              cells?: YaumiyahCellItem[];
            };
            if (res.submission_id) setActiveSubmissionId(res.submission_id);
            if (res.warped_image_url) setWarpedImageUrl(res.warped_image_url);
            if (Array.isArray(res.cells)) setGridCells(res.cells);
            setBannerMsg("Ekstraksi OMR selesai. Silakan cek dan konfirmasi pada Split-Screen Verifier.");
          } else if (job.status === "failed") {
            setErrorMsg(job.error_message || "Pemrosesan gambar OMR gagal. Pastikan 4 ArUco corner terlihat jelas.");
          }
        }
      } catch {
        clearInterval(interval);
      }
    }, 1000);
    return () => clearInterval(interval);
  }, [omrJobId]);

  // Poll NLP job status
  useEffect(() => {
    if (!nlpJobId) return;
    const interval = setInterval(async () => {
      try {
        const job = await fetchJobStatus(nlpJobId);
        setNlpJobStatus(job.status);
        if (job.status === "needs_review" || job.status === "verified" || job.status === "failed") {
          clearInterval(interval);
          if (job.status === "needs_review" && job.result) {
            const res = job.result as {
              session_id?: string;
              transcript_text?: string;
              session_summary?: string;
              audio_file_url?: string | null;
              students?: StudentProgressItem[];
            };
            if (res.session_id) setActiveSessionId(res.session_id);
            if (typeof res.transcript_text === "string") setTranscriptText(res.transcript_text);
            if (res.session_summary) setSessionSummary(res.session_summary);
            if (res.audio_file_url) setRemoteAudioUrl(res.audio_file_url);
            if (Array.isArray(res.students)) setProgressCards(res.students);
            await clearOfflineDraft(weekId);
            setOfflineDraftNotice(null);
            setBannerMsg("Ekstraksi laporan NLP selesai. Silakan cek pada Split-Screen Verifier.");
          } else if (job.status === "failed") {
            setErrorMsg(job.error_message || "Ekstraksi NLP gagal diproses.");
          }
        }
      } catch {
        clearInterval(interval);
      }
    }, 1000);
    return () => clearInterval(interval);
  }, [nlpJobId]);

  const handleSaveAttendance = async () => {
    setSavingAttendance(true);
    setErrorMsg(null);
    setBannerMsg(null);
    try {
      const res = await saveMentorAttendance(weekId, {
        mentor_present: mentorPresent,
        location_note: locationNote,
      });
      setActiveSessionId(res.session_id);
      setBannerMsg(res.message);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan absensi");
    } finally {
      setSavingAttendance(false);
    }
  };

  const handleUploadOmr = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedStudentId || !selectedFile) {
      setErrorMsg("Pilih siswa dan unggah foto lembar amalan terlebih dahulu.");
      return;
    }
    setErrorMsg(null);
    setBannerMsg(null);
    try {
      const accepted = await submitOmrJob(selectedStudentId, weekId, selectedFile);
      setOmrJobId(accepted.job_id);
      setOmrJobStatus(accepted.status);
      setActiveSubmissionId(accepted.reference_id);
      setBannerMsg(`Job OMR diterima (HTTP 202) — memproses di latar belakang...`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengunggah foto OMR");
    }
  };

  const toggleGridCell = (itemCode: string, dayIndex: number) => {
    setGridCells((prev) =>
      prev.map((c) =>
        c.item_code === itemCode && c.day_index === dayIndex
          ? { ...c, final_status: CELL_CYCLE[c.final_status] }
          : c,
      ),
    );
  };

  const handleVerifyOmr = async () => {
    if (!activeSubmissionId) return;
    setVerifyingOmr(true);
    setErrorMsg(null);
    try {
      await verifyOmrSubmission(
        activeSubmissionId,
        gridCells.map((c) => ({
          item_code: c.item_code,
          day_index: c.day_index,
          final_status: c.final_status,
        })),
      );
      setOmrJobStatus("verified");
      setBannerMsg("Verifikasi OMR tersimpan ke database & tercatat di ai_evaluation_logs.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal memverifikasi OMR");
    } finally {
      setVerifyingOmr(false);
    }
  };

  const startRecording = async () => {
    setErrorMsg(null);
    if (typeof window === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setErrorMsg("Browser ini tidak mendukung MediaRecorder API.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      audioChunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(audioChunksRef.current, { type: "audio/webm" });
        setAudioBlob(blob);
        setAudioPreviewUrl(URL.createObjectURL(blob));
        stream.getTracks().forEach((t) => t.stop());
        void saveOfflineDraft({
          weekId,
          text: reportText,
          audioBlob: blob,
          updatedAt: Date.now(),
        });
        setOfflineDraftNotice("Rekaman audio tersimpan sementara di IndexedDB.");
      };
      recorder.start();
      mediaRecorderRef.current = recorder;
      setIsRecording(true);
      setIsPaused(false);
      setRecordSeconds(0);
      timerRef.current = setInterval(() => setRecordSeconds((s) => s + 1), 1000);
    } catch {
      setErrorMsg("Izin mikrofon ditolak atau perangkat audio tidak tersedia.");
    }
  };

  const togglePauseRecording = () => {
    const rec = mediaRecorderRef.current;
    if (!rec) return;
    if (rec.state === "recording") {
      rec.pause();
      setIsPaused(true);
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    } else if (rec.state === "paused") {
      rec.resume();
      setIsPaused(false);
      timerRef.current = setInterval(() => setRecordSeconds((s) => s + 1), 1000);
    }
  };

  const stopRecording = () => {
    mediaRecorderRef.current?.stop();
    setIsRecording(false);
    setIsPaused(false);
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const resetRecording = () => {
    setAudioBlob(null);
    if (audioPreviewUrl) URL.revokeObjectURL(audioPreviewUrl);
    setAudioPreviewUrl(null);
    setRecordSeconds(0);
    void saveOfflineDraft({
      weekId,
      text: reportText,
      audioBlob: null,
      updatedAt: Date.now(),
    });
  };

  const handleSubmitNlp = async () => {
    if (!sessionData) return;
    if (!reportText.trim() && !audioBlob) {
      setErrorMsg("Rekam suara atau ketik ringkasan laporan mentoring terlebih dahulu.");
      return;
    }
    setErrorMsg(null);
    setBannerMsg(null);
    void saveOfflineDraft({
      weekId,
      text: reportText,
      audioBlob,
      updatedAt: Date.now(),
    });
    try {
      const accepted = await submitNlpJob({
        weekId,
        groupId: sessionData.group.id,
        rawText: reportText,
        audioBlob,
      });
      setNlpJobId(accepted.job_id);
      setNlpJobStatus(accepted.status);
      setActiveSessionId(accepted.reference_id);
      setBannerMsg("Laporan mentoring diterima (HTTP 202) — memproses ekstraksi NLP...");
    } catch (err) {
      setOfflineDraftNotice("Koneksi terputus — draf audio & teks aman tersimpan di IndexedDB.");
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengirim laporan NLP");
    }
  };

  const updateProgressCard = (
    index: number,
    patch: Partial<StudentProgressItem>,
  ) => {
    setProgressCards((prev) =>
      prev.map((card, idx) => (idx === index ? { ...card, ...patch } : card)),
    );
  };

  const handleVerifyNlp = async () => {
    if (!activeSessionId) {
      setErrorMsg("Kirim laporan terlebih dahulu sebelum verifikasi.");
      return;
    }
    const unresolved = progressCards.find((c) => !c.student_id);
    if (unresolved) {
      setErrorMsg(`Harap pilih siswa yang tepat untuk entitas ambigu "${unresolved.mentioned_name || unresolved.student_name}" sebelum menyimpan.`);
      return;
    }
    setVerifyingNlp(true);
    setErrorMsg(null);
    try {
      await verifyNlpSession(activeSessionId, {
        transcript_text: transcriptText,
        students: progressCards.map((c) => ({
          student_id: c.student_id!,
          attendance: c.attendance,
          comprehension_score: c.attendance === "hadir" ? (c.comprehension_score ?? 4) : null,
          attitude_notes: c.attitude_notes ?? "",
          sentiment: c.sentiment,
        })),
      });
      setNlpJobStatus("verified");
      setProgressCards((prev) => prev.map((c) => ({ ...c, status: "verified", ambiguous_entity: false })));
      setBannerMsg("Progres seluruh siswa telah terverifikasi & tercatat di ai_evaluation_logs.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan verifikasi NLP");
    } finally {
      setVerifyingNlp(false);
    }
  };

  if (isLoading || loadingPage) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-700" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 pb-12">
      {/* Mobile-friendly top header */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-emerald-700 text-white">
              <Trees className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-bold text-slate-900">
                {sessionData?.group.name ?? "Sesi Mentoring"}
              </h1>
              <p className="truncate text-xs text-slate-500">
                {user?.full_name} • {sessionData?.group.grade_level}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {user?.role === "admin_sekolah" && (
              <Link
                href="/admin"
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700"
              >
                Admin
              </Link>
            )}
            <button
              onClick={logout}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-red-50 hover:text-red-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Keluar
            </button>
          </div>
        </div>

        {/* Week Selector strip */}
        <div className="mx-auto flex max-w-4xl gap-1.5 overflow-x-auto px-4 pb-2.5">
          {weeks.map((w) => {
            const active = w.id === weekId;
            return (
              <Link
                key={w.id}
                href={`/mentor/sesi/${w.id}`}
                className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold transition ${
                  active
                    ? "bg-emerald-700 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                Pekan {w.week_number}
              </Link>
            );
          })}
        </div>

        {/* 3 Integrated Tabs */}
        <div className="mx-auto grid max-w-4xl grid-cols-3 border-t border-slate-100 px-2">
          <button
            onClick={() => setActiveTab("materi")}
            className={`flex items-center justify-center gap-1.5 border-b-2 py-2.5 text-xs font-semibold transition ${
              activeTab === "materi"
                ? "border-emerald-700 text-emerald-800"
                : "border-transparent text-slate-500"
            }`}
          >
            <BookOpen className="h-4 w-4" />
            <span>Materi & Absensi</span>
          </button>
          <button
            onClick={() => setActiveTab("omr")}
            className={`flex items-center justify-center gap-1.5 border-b-2 py-2.5 text-xs font-semibold transition ${
              activeTab === "omr"
                ? "border-emerald-700 text-emerald-800"
                : "border-transparent text-slate-500"
            }`}
          >
            <Camera className="h-4 w-4" />
            <span>Scan Amalan</span>
          </button>
          <button
            onClick={() => setActiveTab("nlp")}
            className={`flex items-center justify-center gap-1.5 border-b-2 py-2.5 text-xs font-semibold transition ${
              activeTab === "nlp"
                ? "border-emerald-700 text-emerald-800"
                : "border-transparent text-slate-500"
            }`}
          >
            <Mic className="h-4 w-4" />
            <span>Laporan NLP</span>
          </button>
        </div>
      </header>

      <main className={`mx-auto space-y-4 px-4 pt-4 ${activeTab === "omr" || activeTab === "nlp" ? "max-w-6xl" : "max-w-4xl"}`}>
        {bannerMsg && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{bannerMsg}</span>
          </div>
        )}
        {errorMsg && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">
            {errorMsg}
          </div>
        )}

        {/* TAB 1: Materi & Absensi Sesi */}
        {activeTab === "materi" && (
          <div className="space-y-4">
            <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="mb-2 flex items-center justify-between">
                <span className="rounded bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                  Kurikulum Pekan {sessionData?.week.week_number} • {sessionData?.group.grade_level}
                </span>
                <span className="text-[11px] text-slate-400">
                  {sessionData?.week.start_date} s.d. {sessionData?.week.end_date}
                </span>
              </div>
              {sessionData?.material ? (
                <>
                  <h2 className="text-base font-bold text-slate-900">{sessionData.material.title}</h2>
                  <p className="mt-2 rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-700">
                    <strong className="block text-slate-900">Target Capaian Kunci:</strong>
                    {sessionData.material.key_objectives}
                  </p>
                </>
              ) : (
                <p className="text-xs text-slate-500">
                  Admin sekolah belum mengunggah materi untuk pekan dan jenjang ini.
                </p>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Absensi & Lokasi Saung Mentor</h3>
              <div className="mt-3 space-y-3">
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setMentorPresent(true)}
                    className={`flex-1 rounded-lg border py-2 text-xs font-semibold transition ${
                      mentorPresent
                        ? "border-emerald-600 bg-emerald-50 text-emerald-800"
                        : "border-slate-200 bg-white text-slate-600"
                    }`}
                  >
                    Hadir Mengajar
                  </button>
                  <button
                    type="button"
                    onClick={() => setMentorPresent(false)}
                    className={`flex-1 rounded-lg border py-2 text-xs font-semibold transition ${
                      !mentorPresent
                        ? "border-rose-600 bg-rose-50 text-rose-800"
                        : "border-slate-200 bg-white text-slate-600"
                    }`}
                  >
                    Berhalangan / Digantikan
                  </button>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Catatan Lokasi / Saung
                  </label>
                  <input
                    type="text"
                    value={locationNote}
                    onChange={(e) => setLocationNote(e.target.value)}
                    placeholder="Contoh: Saung Pinus Atas"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <button
                  type="button"
                  disabled={savingAttendance}
                  onClick={handleSaveAttendance}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-700 px-4 py-2.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
                >
                  {savingAttendance ? <Loader2 className="h-4 w-4 animate-spin" /> : <ClipboardCheck className="h-4 w-4" />}
                  Simpan Absensi Sesi
                </button>
              </div>
            </section>
          </div>
        )}

        {/* TAB 2: Unggah Foto Scan Amalan (OMR) */}
        {activeTab === "omr" && (
          <div className="space-y-4">
            <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-slate-900">Unggah Foto Lembar Yaumiyah (OMR)</h2>
                {omrJobStatus && (
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                    Status Job: {omrJobStatus}
                  </span>
                )}
              </div>

              <form onSubmit={handleUploadOmr} className="mt-3 space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">Pilih Siswa</label>
                  <select
                    value={selectedStudentId}
                    onChange={(e) => setSelectedStudentId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    {sessionData?.group.students.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.full_name} ({s.nis})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Foto Kertas Yaumiyah (Kamera / Galeri)
                  </label>
                  <input
                    type="file"
                    accept="image/*"
                    capture="environment"
                    onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                    className="block w-full rounded-lg border border-dashed border-slate-300 bg-slate-50 p-2.5 text-xs text-slate-600"
                  />
                </div>

                <button
                  type="submit"
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-700 px-4 py-2.5 text-xs font-semibold text-white hover:bg-emerald-800"
                >
                  <Upload className="h-4 w-4" />
                  Kirim ke Antrean OMR (202 Accepted)
                </button>
              </form>
            </section>

            {/* Split-Screen OMR Verifier */}
            {omrLayout && (
              <SplitScreenOmrVerifier
                layout={omrLayout}
                cells={gridCells}
                warpedImageUrl={warpedImageUrl}
                submissionId={activeSubmissionId}
                jobStatus={omrJobStatus}
                isVerifying={verifyingOmr}
                onToggleCell={toggleGridCell}
                onConfirmSave={handleVerifyOmr}
              />
            )}
          </div>
        )}

        {/* TAB 3: Laporan Mentoring (Audio MediaRecorder / Teks + SplitScreenNlpVerifier) */}
        {activeTab === "nlp" && (
          <div className="space-y-4">
            <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-slate-900">Input Laporan Mentoring (Suara / Teks)</h2>
                {nlpJobStatus && (
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                    Status Job: {nlpJobStatus}
                  </span>
                )}
              </div>

              {offlineDraftNotice && (
                <div className="mt-2 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-[11px] font-medium text-sky-800">
                  {offlineDraftNotice}
                </div>
              )}

              {/* Sub-tab Mode Rekam Suara vs Ketik Teks */}
              <div className="mt-3 inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1">
                <button
                  type="button"
                  onClick={() => setNlpInputMode("audio")}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                    nlpInputMode === "audio"
                      ? "bg-white text-emerald-800 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  <Mic className="h-3.5 w-3.5" />
                  Rekam Suara
                </button>
                <button
                  type="button"
                  onClick={() => setNlpInputMode("text")}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                    nlpInputMode === "text"
                      ? "bg-white text-emerald-800 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  <FileText className="h-3.5 w-3.5" />
                  Ketik Teks
                </button>
              </div>

              <div className="mt-3 space-y-3">
                {nlpInputMode === "audio" ? (
                  <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {!isRecording ? (
                        <button
                          type="button"
                          onClick={startRecording}
                          className="inline-flex items-center gap-2 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-700"
                        >
                          <Mic className="h-4 w-4" />
                          Mulai Rekam
                        </button>
                      ) : (
                        <>
                          <button
                            type="button"
                            onClick={togglePauseRecording}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-100"
                          >
                            {isPaused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
                            {isPaused ? "Lanjut" : "Pause"}
                          </button>
                          <button
                            type="button"
                            onClick={stopRecording}
                            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white"
                          >
                            <Square className="h-3.5 w-3.5 fill-current" />
                            Stop ({String(Math.floor(recordSeconds / 60)).padStart(2, "0")}:
                            {String(recordSeconds % 60).padStart(2, "0")})
                          </button>
                        </>
                      )}

                      {audioBlob && !isRecording && (
                        <button
                          type="button"
                          onClick={resetRecording}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          Rekam Ulang
                        </button>
                      )}
                    </div>

                    {audioPreviewUrl && (
                      <audio controls src={audioPreviewUrl} className="h-9 w-full" />
                    )}
                  </div>
                ) : (
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Catatan Laporan Mentoring (Bahasa Indonesia)
                    </label>
                    <textarea
                      rows={4}
                      value={reportText}
                      onChange={(e) => {
                        const val = e.target.value;
                        setReportText(val);
                        void saveOfflineDraft({
                          weekId,
                          text: val,
                          audioBlob,
                          updatedAt: Date.now(),
                        });
                      }}
                      placeholder="Contoh: Alhamdulillah hari ini Farhan dan Zayd hadir, Farhan sangat paham materi shalat awal waktu, sedangkan Rayyan izin acara keluarga..."
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                )}

                <button
                  type="button"
                  onClick={handleSubmitNlp}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-700 px-4 py-2.5 text-xs font-semibold text-white hover:bg-emerald-800"
                >
                  <Send className="h-4 w-4" />
                  Proses Laporan ke Antrean NLP (202 Accepted)
                </button>
              </div>
            </section>

            {/* Split-Screen NLP Verifier */}
            <SplitScreenNlpVerifier
              roster={sessionData?.group.students ?? []}
              audioFileUrl={remoteAudioUrl}
              localAudioPreviewUrl={audioPreviewUrl}
              transcriptText={transcriptText}
              sessionSummary={sessionSummary}
              cards={progressCards}
              reportStatus={nlpJobStatus}
              isVerifying={verifyingNlp}
              onChangeTranscript={setTranscriptText}
              onUpdateCard={updateProgressCard}
              onConfirmSave={handleVerifyNlp}
            />
          </div>
        )}
      </main>
    </div>
  );
}
