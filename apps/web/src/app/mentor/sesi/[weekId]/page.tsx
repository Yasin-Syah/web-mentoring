"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  BookOpen,
  Camera,
  CheckCircle2,
  Circle,
  ClipboardCheck,
  FileText,
  Loader2,
  LogOut,
  Mic,
  Pause,
  Play,
  RotateCcw,
  Save,
  Send,
  Sparkles,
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
  YaumiyahMode,
  fetchJobStatus,
  fetchMentorSession,
  fetchOmrLayout,
  fetchWeeks,
  resolveStorageUrl,
  saveMentorAttendance,
  saveMentorDailyMutabaah,
  submitNlpJob,
  submitOmrJob,
  verifyNlpSession,
  verifyOmrSubmission,
} from "@/lib/api";
import { SplitScreenNlpVerifier } from "@/components/SplitScreenNlpVerifier";
import { SplitScreenOmrVerifier } from "@/components/SplitScreenOmrVerifier";
import { clearOfflineDraft, loadOfflineDraft, saveOfflineDraft } from "@/lib/offlineDrafts";
import { useAuth } from "@/lib/auth";
import { getJobStatusBadgeClass, getJobStatusLabel } from "@/lib/uiLabels";

type TabKey = "materi" | "omr" | "nlp";

const CELL_CYCLE: Record<CellStatus, CellStatus> = {
  done: "missed",
  missed: "ambiguous",
  ambiguous: "done",
};

async function compressImageIfNeeded(file: File): Promise<File> {
  if (file.size <= 2.5 * 1024 * 1024 || !file.type.startsWith("image/")) {
    return file;
  }
  return new Promise<File>((resolve) => {
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);
    img.onload = () => {
      URL.revokeObjectURL(objectUrl);
      const maxDim = 1800;
      let { width, height } = img;
      if (width > maxDim || height > maxDim) {
        const scale = Math.min(maxDim / width, maxDim / height);
        width = Math.round(width * scale);
        height = Math.round(height * scale);
      }
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        resolve(file);
        return;
      }
      ctx.drawImage(img, 0, 0, width, height);
      canvas.toBlob(
        (blob) => {
          if (!blob || blob.size >= file.size) {
            resolve(file);
            return;
          }
          const safeName = file.name.replace(/\.[^.]+$/, "") + ".jpg";
          resolve(new File([blob], safeName, { type: "image/jpeg" }));
        },
        "image/jpeg",
        0.86,
      );
    };
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      resolve(file);
    };
    img.src = objectUrl;
  });
}

export default function MentorSessionPage() {
  const params = useParams<{ weekId: string }>();
  const weekId = params.weekId;
  const router = useRouter();
  const { user, activeInstitution, isLoading, logout } = useAuth();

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

  // Tab 2: OMR Scan & Web Daily Mutaba'ah
  const [tab2InputMode, setTab2InputMode] = useState<"web" | "paper">("web");
  const [webDailyView, setWebDailyView] = useState<"day" | "matrix">("day");
  const [selectedDayIdx, setSelectedDayIdx] = useState<number>(() => {
    const jsDay = new Date().getDay();
    return jsDay === 0 ? 7 : jsDay;
  });
  const [savingWebMutabaah, setSavingWebMutabaah] = useState(false);
  const [selectedStudentId, setSelectedStudentId] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [omrJobId, setOmrJobId] = useState<string | null>(null);
  const [omrJobStatus, setOmrJobStatus] = useState<string | null>(null);
  const [activeSubmissionId, setActiveSubmissionId] = useState<string | null>(null);
  const [warpedImageUrl, setWarpedImageUrl] = useState<string | null>(null);
  const [gridCells, setGridCells] = useState<YaumiyahCellItem[]>([]);
  const [submittingOmr, setSubmittingOmr] = useState(false);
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
  const [submittingNlp, setSubmittingNlp] = useState(false);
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
      const effectiveMode: YaumiyahMode =
        detail.yaumiyah_mode ?? (activeInstitution?.yaumiyah_mode as YaumiyahMode) ?? "paper";
      if (effectiveMode === "paper") {
        setTab2InputMode("paper");
      } else if (effectiveMode === "web_daily") {
        setTab2InputMode("web");
      }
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
        setOfflineDraftNotice("Rekaman atau catatan sebelumnya tersimpan otomatis di perangkat ini.");
      }

      const firstStudentId = detail.group.students[0]?.id ?? "";
      setSelectedStudentId((prev) => prev || firstStudentId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal memuat data sesi mentor");
    } finally {
      setLoadingPage(false);
    }
  }, [weekId, activeInstitution?.yaumiyah_mode]);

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
    if (omrJobId && (omrJobStatus === "queued" || omrJobStatus === "processing")) {
      return;
    }
    const sub = sessionData.submissions.find((s) => s.student_id === selectedStudentId);
    if (sub) {
      setActiveSubmissionId(sub.id);
      setWarpedImageUrl(sub.warped_image_url ?? null);
      setGridCells(sub.cells);
      setOmrJobStatus(sub.status);
      setOmrJobId(null);
    } else if (omrLayout) {
      setActiveSubmissionId(null);
      setWarpedImageUrl(null);
      setOmrJobStatus(null);
      setOmrJobId(null);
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
  }, [selectedStudentId, sessionData, omrLayout]); // eslint-disable-line react-hooks/exhaustive-deps

  // Clean up recording timer on unmount
  useEffect(() => {
    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, []);

  // Poll OMR job status (with retry tolerance & timeout guard)
  useEffect(() => {
    if (!omrJobId) return;
    let consecutiveErrors = 0;
    const startedAt = Date.now();
    const interval = setInterval(async () => {
      if (Date.now() - startedAt > 150000) {
        clearInterval(interval);
        setOmrJobId(null);
        setOmrJobStatus("failed");
        setErrorMsg("Pembacaan foto terlalu lama. Silakan kirim ulang dengan foto yang lebih terang.");
        return;
      }
      try {
        const job = await fetchJobStatus(omrJobId);
        consecutiveErrors = 0;
        setOmrJobStatus(job.status);
        if (job.status === "needs_review" || job.status === "verified" || job.status === "failed") {
          clearInterval(interval);
          setOmrJobId(null);
          if (job.status === "needs_review" && job.result) {
            const res = job.result as {
              submission_id?: string;
              warped_image_url?: string;
              cells?: YaumiyahCellItem[];
            };
            if (res.submission_id) setActiveSubmissionId(res.submission_id);
            if (res.warped_image_url) setWarpedImageUrl(res.warped_image_url);
            if (Array.isArray(res.cells)) setGridCells(res.cells);
            setBannerMsg("Pembacaan lembar amalan selesai. Silakan cek dan konfirmasi kotak di bawah.");
          } else if (job.status === "failed") {
            setErrorMsg(
              job.error_message ||
                "Foto lembar amalan belum terbaca jelas. Pastikan kertas terang dan keempat sudutnya terlihat di kamera.",
            );
          }
        }
      } catch {
        consecutiveErrors += 1;
        if (consecutiveErrors >= 5) {
          clearInterval(interval);
          setOmrJobId(null);
          setOmrJobStatus("failed");
          setErrorMsg("Koneksi ke server terputus saat memeriksa hasil foto. Silakan muat ulang halaman.");
        }
      }
    }, 1500);
    return () => clearInterval(interval);
  }, [omrJobId]);

  // Poll NLP job status (with retry tolerance & timeout guard)
  useEffect(() => {
    if (!nlpJobId) return;
    let consecutiveErrors = 0;
    const startedAt = Date.now();
    const interval = setInterval(async () => {
      if (Date.now() - startedAt > 150000) {
        clearInterval(interval);
        setNlpJobId(null);
        setNlpJobStatus("failed");
        setErrorMsg("Pemrosesan laporan terlalu lama. Silakan kirim ulang atau gunakan tab Ketik Catatan.");
        return;
      }
      try {
        const job = await fetchJobStatus(nlpJobId);
        consecutiveErrors = 0;
        setNlpJobStatus(job.status);
        if (job.status === "needs_review" || job.status === "verified" || job.status === "failed") {
          clearInterval(interval);
          setNlpJobId(null);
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
            setBannerMsg("Catatan laporan per siswa sudah dirangkum. Silakan cek kesesuaiannya di bawah.");
          } else if (job.status === "failed") {
            setErrorMsg(
              job.error_message ||
                "Laporan belum dapat dirangkum otomatis. Silakan periksa rekaman atau ketik catatan ringkas.",
            );
          }
        }
      } catch {
        consecutiveErrors += 1;
        if (consecutiveErrors >= 5) {
          clearInterval(interval);
          setNlpJobId(null);
          setNlpJobStatus("failed");
          setErrorMsg("Koneksi terputus saat memproses laporan. Rekaman Anda aman tersimpan di perangkat ini.");
        }
      }
    }, 1500);
    return () => clearInterval(interval);
  }, [nlpJobId, weekId]);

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
    if (submittingOmr) return;
    if (!selectedStudentId || !selectedFile) {
      setErrorMsg("Pilih siswa dan unggah foto lembar amalan terlebih dahulu.");
      return;
    }
    setSubmittingOmr(true);
    setErrorMsg(null);
    setBannerMsg(null);
    try {
      const preparedFile = await compressImageIfNeeded(selectedFile);
      const accepted = await submitOmrJob(selectedStudentId, weekId, preparedFile);
      setOmrJobId(accepted.job_id);
      setOmrJobStatus(accepted.status);
      setActiveSubmissionId(accepted.reference_id);
      setBannerMsg("Foto diterima — sedang membaca lembar amalan...");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengunggah foto lembar amalan");
    } finally {
      setSubmittingOmr(false);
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
      setBannerMsg("Lembar amalan berhasil dikonfirmasi dan disimpan.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan verifikasi lembar amalan");
    } finally {
      setVerifyingOmr(false);
    }
  };

  const startRecording = async () => {
    setErrorMsg(null);
    if (typeof window === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setErrorMsg(
        "Perangkat atau browser ini belum mendukung rekam suara langsung. Silakan gunakan tab Ketik Teks.",
      );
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
        setAudioPreviewUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return URL.createObjectURL(blob);
        });
        stream.getTracks().forEach((t) => t.stop());
        void saveOfflineDraft({
          weekId,
          text: reportText,
          audioBlob: blob,
          updatedAt: Date.now(),
        });
        setOfflineDraftNotice("Rekaman suara tersimpan otomatis di perangkat ini.");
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

  const setBinaryCell = (itemCode: string, dayIndex: number, nextStatus: "done" | "missed") => {
    setGridCells((prev) => {
      const idx = prev.findIndex((c) => c.item_code === itemCode && c.day_index === dayIndex);
      if (idx === -1) return prev;
      const copy = [...prev];
      copy[idx] = { ...copy[idx], final_status: nextStatus };
      return copy;
    });
  };

  const toggleBinaryCell = (itemCode: string, dayIndex: number) => {
    const current = gridCells.find((c) => c.item_code === itemCode && c.day_index === dayIndex);
    setBinaryCell(itemCode, dayIndex, current?.final_status === "done" ? "missed" : "done");
  };

  const markAllSelectedDayDone = () => {
    if (!omrLayout) return;
    setGridCells((prev) =>
      prev.map((c) => (c.day_index === selectedDayIdx ? { ...c, final_status: "done" } : c)),
    );
  };

  const handleSaveWebMutabaah = async () => {
    if (!selectedStudentId || !weekId || !omrLayout || savingWebMutabaah) return;
    setSavingWebMutabaah(true);
    setBannerMsg(null);
    setErrorMsg(null);
    try {
      const payloadCells = gridCells.map((c) => ({
        item_code: c.item_code,
        day_index: c.day_index,
        final_status: (c.final_status === "done" ? "done" : "missed") as "done" | "missed",
      }));
      const res = await saveMentorDailyMutabaah({
        student_id: selectedStudentId,
        week_id: weekId,
        cells: payloadCells,
        auto_verify: true,
      });
      setActiveSubmissionId(res.submission_id);
      setOmrJobStatus(res.status);
      setSessionData((prev) => {
        if (!prev) return prev;
        const existingIdx = prev.submissions.findIndex((s) => s.student_id === selectedStudentId);
        const updatedSub = {
          id: res.submission_id,
          student_id: selectedStudentId,
          week_id: weekId,
          status: res.status,
          warped_image_url: null,
          cells: gridCells.map((c) => ({
            ...c,
            final_status: (c.final_status === "done" ? "done" : "missed") as CellStatus,
          })),
        };
        const nextSubs = [...prev.submissions];
        if (existingIdx >= 0) {
          nextSubs[existingIdx] = updatedSub;
        } else {
          nextSubs.push(updatedSub);
        }
        return { ...prev, submissions: nextSubs };
      });
      const stName =
        sessionData?.group.students.find((s) => s.id === selectedStudentId)?.full_name ?? "siswa";
      setBannerMsg(`Mutaba'ah harian ${stName} berhasil disimpan dan dikonfirmasi.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan mutaba'ah harian");
    } finally {
      setSavingWebMutabaah(false);
    }
  };

  const yaumiyahMode: YaumiyahMode =
    sessionData?.yaumiyah_mode ?? (activeInstitution?.yaumiyah_mode as YaumiyahMode) ?? "paper";
  const showWebPanel = yaumiyahMode === "web_daily" || (yaumiyahMode === "hybrid" && tab2InputMode === "web");
  const tab2Label =
    yaumiyahMode === "web_daily"
      ? "2. Mutaba'ah Harian"
      : yaumiyahMode === "hybrid"
        ? "2. Mutaba'ah Amalan"
        : "2. Foto Amalan";

  const handleSubmitNlp = async () => {
    if (!sessionData || submittingNlp) return;
    const isAudioMode = nlpInputMode === "audio";
    if (isAudioMode && !audioBlob) {
      setErrorMsg("Rekam suara terlebih dahulu sebelum mengirim, atau pindah ke tab Ketik Catatan.");
      return;
    }
    if (!isAudioMode && !reportText.trim()) {
      setErrorMsg("Ketik ringkasan laporan mentoring terlebih dahulu sebelum mengirim.");
      return;
    }
    setSubmittingNlp(true);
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
        rawText: isAudioMode ? undefined : reportText.trim(),
        audioBlob: isAudioMode ? audioBlob : null,
      });
      setNlpJobId(accepted.job_id);
      setNlpJobStatus(accepted.status);
      setActiveSessionId(accepted.reference_id);
      setBannerMsg("Laporan diterima — sedang mendengarkan dan merangkum catatan per siswa...");
    } catch (err) {
      setOfflineDraftNotice(
        "Koneksi terputus — rekaman suara dan catatan Anda aman tersimpan di perangkat ini.",
      );
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengirim laporan mentoring");
    } finally {
      setSubmittingNlp(false);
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
      setErrorMsg(
        `Mohon pilih nama siswa yang sesuai untuk "${unresolved.mentioned_name || unresolved.student_name}" sebelum menyimpan.`,
      );
      return;
    }
    const seenIds = new Set<string>();
    for (const c of progressCards) {
      if (c.student_id && seenIds.has(c.student_id)) {
        setErrorMsg(
          `Nama "${c.student_name}" terpilih lebih dari satu kali. Mohon pastikan setiap kartu mewakili siswa yang berbeda.`,
        );
        return;
      }
      if (c.student_id) seenIds.add(c.student_id);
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
      setBannerMsg("Perkembangan seluruh siswa berhasil dikonfirmasi dan disimpan.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal menyimpan laporan perkembangan siswa");
    } finally {
      setVerifyingNlp(false);
    }
  };

  if (isLoading || loadingPage) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5]">
        <div className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white px-5 py-3.5 shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-medium text-stone-700">Memuat jadwal mentoring...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#FAF8F5] pb-14">
      {/* Header ramah seluler */}
      <header className="sticky top-0 z-20 border-b border-stone-200 bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-800 text-white shadow-sm">
              <Trees className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-bold text-stone-900 sm:text-base">
                {sessionData?.group.name ?? "Sesi Mentoring"}
              </h1>
              <p className="truncate text-xs text-stone-500">
                {user?.full_name} • {sessionData?.group.grade_level}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {(user?.role === "admin_sekolah" || user?.role === "master_admin") && (
              <Link
                href="/admin"
                className="rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-xs font-semibold text-stone-700 transition hover:bg-stone-100"
              >
                Kelola Instansi
              </Link>
            )}
            <button
              onClick={logout}
              className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-600 transition hover:bg-rose-50 hover:text-rose-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Keluar
            </button>
          </div>
        </div>

        {/* Pemilih Pekan */}
        <div className="mx-auto flex max-w-4xl gap-1.5 overflow-x-auto px-4 pb-2.5">
          {weeks.map((w) => {
            const active = w.id === weekId;
            return (
              <Link
                key={w.id}
                href={`/mentor/sesi/${w.id}`}
                className={`shrink-0 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                  active
                    ? "bg-emerald-800 text-white shadow-sm"
                    : "bg-stone-100 text-stone-600 hover:bg-stone-200"
                }`}
              >
                Pekan {w.week_number}
              </Link>
            );
          })}
        </div>

        {/* 3 Tab Berurutan Ramah Sentuhan */}
        <div className="mx-auto grid max-w-4xl grid-cols-3 gap-1 border-t border-stone-100 px-2 py-1.5 sm:px-4">
          <button
            onClick={() => setActiveTab("materi")}
            className={`flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl px-2 py-2 text-[11px] font-semibold transition sm:text-xs ${
              activeTab === "materi"
                ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                : "text-stone-500 hover:bg-stone-50 hover:text-stone-800"
            }`}
          >
            <BookOpen className="h-4 w-4 shrink-0" />
            <span className="truncate">1. Materi &amp; Absensi</span>
          </button>
          <button
            onClick={() => setActiveTab("omr")}
            className={`flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl px-2 py-2 text-[11px] font-semibold transition sm:text-xs ${
              activeTab === "omr"
                ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                : "text-stone-500 hover:bg-stone-50 hover:text-stone-800"
            }`}
          >
            <Camera className="h-4 w-4 shrink-0" />
            <span className="truncate">{tab2Label}</span>
          </button>
          <button
            onClick={() => setActiveTab("nlp")}
            className={`flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl px-2 py-2 text-[11px] font-semibold transition sm:text-xs ${
              activeTab === "nlp"
                ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                : "text-stone-500 hover:bg-stone-50 hover:text-stone-800"
            }`}
          >
            <Mic className="h-4 w-4 shrink-0" />
            <span className="truncate">3. Laporan Mentoring</span>
          </button>
        </div>
      </header>

      <main
        className={`mx-auto space-y-4 px-4 pt-5 ${
          activeTab === "omr" || activeTab === "nlp" ? "max-w-6xl" : "max-w-4xl"
        }`}
      >
        {bannerMsg && (
          <div className="flex items-center gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900 shadow-xs">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" />
            <span>{bannerMsg}</span>
          </div>
        )}
        {errorMsg && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800 shadow-xs">
            {errorMsg}
          </div>
        )}

        {/* TAB 1: 1. Materi & Absensi */}
        {activeTab === "materi" && (
          <div className="space-y-4">
            <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800">
                  Kurikulum Pekan {sessionData?.week.week_number} • {sessionData?.group.grade_level}
                </span>
                <span className="text-xs text-stone-400">
                  {sessionData?.week.start_date} s.d. {sessionData?.week.end_date}
                </span>
              </div>
              {sessionData?.material ? (
                <>
                  <h2 className="text-base font-bold text-stone-900 sm:text-lg">
                    {sessionData.material.title}
                  </h2>
                  <div className="mt-3 rounded-xl border border-stone-100 bg-stone-50 p-3.5 text-xs leading-relaxed text-stone-700 sm:text-sm">
                    <strong className="mb-1 block text-stone-900">Target Capaian Pekan Ini:</strong>
                    {sessionData.material.key_objectives}
                  </div>
                  {sessionData.material.file_url && (
                    <div className="mt-3.5">
                      <a
                        href={resolveStorageUrl(sessionData.material.file_url) ?? "#"}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-900 transition hover:bg-emerald-100 sm:text-sm"
                      >
                        <FileText className="h-4 w-4 text-emerald-800" />
                        Buka / Unduh Materi (PDF)
                      </a>
                    </div>
                  )}
                </>
              ) : (
                <p className="text-xs text-stone-500 sm:text-sm">
                  Admin sekolah belum mengunggah materi pembinaan untuk pekan dan jenjang ini.
                </p>
              )}
            </section>

            <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-bold text-stone-900">Absensi &amp; Lokasi Mentoring</h3>
              <p className="mt-0.5 text-xs text-stone-500">
                Catat kehadiran Anda dan lokasi saung kegiatan hari ini.
              </p>
              <div className="mt-4 space-y-4">
                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    onClick={() => setMentorPresent(true)}
                    className={`flex min-h-[46px] items-center justify-center rounded-xl border px-3 py-2.5 text-xs font-semibold transition sm:text-sm ${
                      mentorPresent
                        ? "border-emerald-700 bg-emerald-50 text-emerald-900 ring-1 ring-emerald-200"
                        : "border-stone-200 bg-white text-stone-600 hover:bg-stone-50"
                    }`}
                  >
                    Hadir Mengajar
                  </button>
                  <button
                    type="button"
                    onClick={() => setMentorPresent(false)}
                    className={`flex min-h-[46px] items-center justify-center rounded-xl border px-3 py-2.5 text-xs font-semibold transition sm:text-sm ${
                      !mentorPresent
                        ? "border-rose-600 bg-rose-50 text-rose-800 ring-1 ring-rose-200"
                        : "border-stone-200 bg-white text-stone-600 hover:bg-stone-50"
                    }`}
                  >
                    Berhalangan / Digantikan
                  </button>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                    Catatan Lokasi / Saung
                  </label>
                  <input
                    type="text"
                    value={locationNote}
                    onChange={(e) => setLocationNote(e.target.value)}
                    placeholder="Contoh: Saung Pinus Atas"
                    className="w-full rounded-xl border border-stone-200 bg-stone-50/40 px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700 focus:bg-white focus:ring-2 focus:ring-emerald-100"
                  />
                </div>

                <button
                  type="button"
                  disabled={savingAttendance}
                  onClick={handleSaveAttendance}
                  className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60"
                >
                  {savingAttendance ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <ClipboardCheck className="h-4 w-4" />
                  )}
                  Simpan Absensi Sesi
                </button>
              </div>
            </section>
          </div>
        )}

        {/* TAB 2: Mutaba'ah Amalan (Web Harian / Foto Kertas) */}
        {activeTab === "omr" && (
          <div className="space-y-4">
            {yaumiyahMode === "hybrid" && (
              <div className="grid grid-cols-2 gap-1.5 rounded-2xl border border-stone-200 bg-white p-1.5 shadow-sm">
                <button
                  type="button"
                  onClick={() => setTab2InputMode("web")}
                  className={`min-h-[42px] rounded-xl px-3 py-2 text-xs font-semibold transition ${
                    tab2InputMode === "web"
                      ? "bg-emerald-800 text-white shadow-sm"
                      : "text-stone-600 hover:bg-stone-100"
                  }`}
                >
                  Input Web Harian
                </button>
                <button
                  type="button"
                  onClick={() => setTab2InputMode("paper")}
                  className={`min-h-[42px] rounded-xl px-3 py-2 text-xs font-semibold transition ${
                    tab2InputMode === "paper"
                      ? "bg-emerald-800 text-white shadow-sm"
                      : "text-stone-600 hover:bg-stone-100"
                  }`}
                >
                  Foto Lembar Kertas
                </button>
              </div>
            )}

            {showWebPanel && omrLayout ? (
              <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 pb-4">
                  <div>
                    <h2 className="text-base font-bold text-stone-900">
                      Input &amp; Konfirmasi Mutaba&apos;ah Harian
                    </h2>
                    <p className="mt-0.5 text-xs text-stone-500">
                      Centang amalan harian langsung di web atau tinjau isian siswa/wali lalu konfirmasi.
                    </p>
                  </div>
                  {omrJobStatus && (
                    <span
                      className={`rounded-full border px-3 py-1 text-xs font-semibold ${getJobStatusBadgeClass(omrJobStatus)}`}
                    >
                      {getJobStatusLabel(omrJobStatus)}
                    </span>
                  )}
                </div>

                <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Pilih Siswa
                    </label>
                    <select
                      value={selectedStudentId}
                      onChange={(e) => setSelectedStudentId(e.target.value)}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                    >
                      {sessionData?.group.students.map((s) => {
                        const sub = sessionData.submissions.find((x) => x.student_id === s.id);
                        const statusTag =
                          sub?.status === "verified"
                            ? "Sudah dikonfirmasi"
                            : sub?.status === "needs_review"
                              ? "Perlu dicek mentor"
                              : "Belum diisi";
                        return (
                          <option key={s.id} value={s.id}>
                            {s.full_name} — {statusTag}
                          </option>
                        );
                      })}
                    </select>
                  </div>

                  <div className="flex flex-col justify-end">
                    <div className="grid grid-cols-2 gap-1 rounded-xl bg-stone-100 p-1">
                      <button
                        type="button"
                        onClick={() => setWebDailyView("day")}
                        className={`rounded-lg px-3 py-2 text-xs font-semibold transition ${
                          webDailyView === "day"
                            ? "bg-white text-emerald-800 shadow-sm"
                            : "text-stone-600 hover:text-stone-900"
                        }`}
                      >
                        Per Hari (Sen–Aha)
                      </button>
                      <button
                        type="button"
                        onClick={() => setWebDailyView("matrix")}
                        className={`rounded-lg px-3 py-2 text-xs font-semibold transition ${
                          webDailyView === "matrix"
                            ? "bg-white text-emerald-800 shadow-sm"
                            : "text-stone-600 hover:text-stone-900"
                        }`}
                      >
                        Ringkasan 7 Hari
                      </button>
                    </div>
                  </div>
                </div>

                {webDailyView === "day" ? (
                  <div className="mt-4 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="grid flex-1 grid-cols-7 gap-1.5">
                        {omrLayout.grid.days.map((dayLabel, idx) => {
                          const dIdx = idx + 1;
                          const count = gridCells.filter(
                            (c) => c.day_index === dIdx && c.final_status === "done",
                          ).length;
                          const active = selectedDayIdx === dIdx;
                          return (
                            <button
                              key={dayLabel}
                              type="button"
                              onClick={() => setSelectedDayIdx(dIdx)}
                              className={`flex flex-col items-center rounded-xl border px-1 py-2 text-center transition ${
                                active
                                  ? "border-emerald-700 bg-emerald-800 text-white shadow-sm"
                                  : count > 0
                                    ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                                    : "border-stone-200 bg-stone-50 text-stone-600"
                              }`}
                            >
                              <span className="text-[11px] font-bold">{dayLabel}</span>
                              <span
                                className={`text-[10px] font-semibold ${
                                  active ? "text-emerald-100" : "text-stone-500"
                                }`}
                              >
                                {count}/{omrLayout.grid.items.length}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold text-stone-600">
                        Hari terpilih: <span className="text-stone-900">{omrLayout.grid.days[selectedDayIdx - 1]}</span>
                      </p>
                      <button
                        type="button"
                        onClick={markAllSelectedDayDone}
                        className="inline-flex items-center gap-1 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        Tandai Semua Hari Ini
                      </button>
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {omrLayout.grid.items.map((item) => {
                        const cell = gridCells.find(
                          (c) => c.item_code === item.code && c.day_index === selectedDayIdx,
                        );
                        const done = cell?.final_status === "done";
                        return (
                          <button
                            key={item.code}
                            type="button"
                            onClick={() => toggleBinaryCell(item.code, selectedDayIdx)}
                            className={`flex min-h-[50px] items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-left transition ${
                              done
                                ? "border-emerald-600 bg-emerald-50 text-emerald-950"
                                : "border-stone-200 bg-stone-50/50 text-stone-700 hover:bg-stone-50"
                            }`}
                          >
                            <span className="text-xs font-semibold sm:text-sm">{item.label}</span>
                            {done ? (
                              <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-700 px-2.5 py-0.5 text-[11px] font-semibold text-white">
                                <CheckCircle2 className="h-3 w-3" />
                                Terlaksana
                              </span>
                            ) : (
                              <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-stone-200 px-2.5 py-0.5 text-[11px] font-semibold text-stone-600">
                                <Circle className="h-3 w-3" />
                                Belum
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : (
                  <div className="mt-4 overflow-x-auto rounded-xl border border-stone-200">
                    <table className="w-full min-w-[460px] text-left text-xs">
                      <thead className="bg-stone-50 text-stone-600">
                        <tr>
                          <th className="px-3 py-2.5 font-semibold">Amalan</th>
                          {omrLayout.grid.days.map((d) => (
                            <th key={d} className="px-2 py-2.5 text-center font-semibold">
                              {d}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-stone-100">
                        {omrLayout.grid.items.map((item) => (
                          <tr key={item.code}>
                            <td className="px-3 py-2 font-medium text-stone-800">{item.label}</td>
                            {omrLayout.grid.days.map((_, idx) => {
                              const dIdx = idx + 1;
                              const cell = gridCells.find(
                                (c) => c.item_code === item.code && c.day_index === dIdx,
                              );
                              const done = cell?.final_status === "done";
                              return (
                                <td key={dIdx} className="px-1.5 py-1.5 text-center">
                                  <button
                                    type="button"
                                    onClick={() => toggleBinaryCell(item.code, dIdx)}
                                    aria-label={`${item.label} hari ${omrLayout.grid.days[idx]}`}
                                    className={`inline-flex h-8 w-8 items-center justify-center rounded-lg border transition ${
                                      done
                                        ? "border-emerald-600 bg-emerald-700 text-white"
                                        : "border-stone-200 bg-stone-50 text-stone-400 hover:bg-stone-100"
                                    }`}
                                  >
                                    {done ? "✓" : "·"}
                                  </button>
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                <div className="mt-5 flex flex-col gap-2 border-t border-stone-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-xs text-stone-500">
                    Total terlaksana pekan ini:{" "}
                    <strong className="text-emerald-800">
                      {gridCells.filter((c) => c.final_status === "done").length}/{gridCells.length}
                    </strong>{" "}
                    kotak
                  </p>
                  <button
                    type="button"
                    disabled={savingWebMutabaah || !selectedStudentId}
                    onClick={handleSaveWebMutabaah}
                    className="inline-flex min-h-[46px] items-center justify-center gap-2 rounded-xl bg-emerald-800 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:opacity-60"
                  >
                    {savingWebMutabaah ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Save className="h-4 w-4" />
                    )}
                    {savingWebMutabaah ? "Menyimpan..." : "Simpan & Konfirmasi Mutaba'ah"}
                  </button>
                </div>
              </section>
            ) : (
              <>
                <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-base font-bold text-stone-900">Unggah Foto Lembar Amalan</h2>
                      <p className="mt-0.5 text-xs text-stone-500">
                        Foto lembar mutaba&apos;ah yaumiyah siswa untuk dibaca otomatis.
                      </p>
                    </div>
                    {omrJobStatus && (
                      <span
                        className={`rounded-full border px-3 py-1 text-xs font-semibold ${getJobStatusBadgeClass(omrJobStatus)}`}
                      >
                        {getJobStatusLabel(omrJobStatus)}
                      </span>
                    )}
                  </div>

                  {(omrJobStatus === "queued" || omrJobStatus === "processing") && (
                    <div className="mt-3 flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-900">
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin text-amber-700" />
                      <span>Sedang membaca tanda centang pada foto lembar amalan...</span>
                    </div>
                  )}

                  <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5 text-xs text-emerald-900">
                    <strong>Tips foto agar terbaca rapi:</strong> Letakkan kertas di tempat datar dan terang, lalu pastikan seluruh halaman dan keempat tanda sudut kertas masuk ke bingkai kamera.
                  </div>

                  <form onSubmit={handleUploadOmr} className="mt-4 space-y-3.5">
                    <div>
                      <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                        Pilih Siswa
                      </label>
                      <select
                        value={selectedStudentId}
                        onChange={(e) => setSelectedStudentId(e.target.value)}
                        className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700"
                      >
                        {sessionData?.group.students.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.full_name} ({s.nis})
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                        Foto Lembar Yaumiyah (Kamera HP / Galeri)
                      </label>
                      <input
                        type="file"
                        accept="image/*"
                        capture="environment"
                        onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                        className="block w-full rounded-xl border border-dashed border-stone-300 bg-stone-50 p-3 text-xs text-stone-600 file:mr-3 file:rounded-lg file:border-0 file:bg-emerald-800 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white hover:file:bg-emerald-900"
                      />
                    </div>

                    <button
                      type="submit"
                      disabled={
                        submittingOmr ||
                        (omrJobId !== null &&
                          (omrJobStatus === "queued" || omrJobStatus === "processing"))
                      }
                      className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {submittingOmr ||
                      (omrJobId !== null &&
                        (omrJobStatus === "queued" || omrJobStatus === "processing")) ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Upload className="h-4 w-4" />
                      )}
                      {submittingOmr
                        ? "Mengunggah foto..."
                        : omrJobId !== null &&
                            (omrJobStatus === "queued" || omrJobStatus === "processing")
                          ? "Sedang membaca lembar..."
                          : "Baca Lembar Amalan"}
                    </button>
                  </form>
                </section>

                {/* Panel Pemeriksaan Lembar Amalan */}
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
              </>
            )}
          </div>
        )}

        {/* TAB 3: 3. Laporan Mentoring */}
        {activeTab === "nlp" && (
          <div className="space-y-4">
            <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-stone-900">
                    Ceritakan Jalannya Mentoring
                  </h2>
                  <p className="mt-0.5 text-xs text-stone-500">
                    Rekam suara Anda atau tulis catatan singkat, lalu sistem membantu merangkum laporan tiap siswa.
                  </p>
                </div>
                {nlpJobStatus && (
                  <span
                    className={`rounded-full border px-3 py-1 text-xs font-semibold ${getJobStatusBadgeClass(nlpJobStatus)}`}
                  >
                    {getJobStatusLabel(nlpJobStatus)}
                  </span>
                )}
              </div>

              {(nlpJobStatus === "queued" || nlpJobStatus === "processing") && (
                <div className="mt-3 flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-900">
                  <Loader2 className="h-4 w-4 shrink-0 animate-spin text-amber-700" />
                  <span>Sedang mendengarkan dan merangkum catatan per siswa...</span>
                </div>
              )}

              {offlineDraftNotice && (
                <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5 text-xs font-medium text-emerald-900">
                  {offlineDraftNotice}
                </div>
              )}

              <div className="mt-3 rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-3 text-xs leading-relaxed text-stone-700">
                <p className="font-semibold text-stone-900">Panduan singkat saat bercerita:</p>
                <p className="mt-1">
                  Sebutkan kehadiran siswa, siapa yang sudah memahami materi dengan baik, serta siapa yang perlu pendampingan khusus pekan ini.
                </p>
              </div>

              {/* Pilihan Rekam Suara vs Ketik Catatan */}
              <div className="mt-4 grid grid-cols-2 gap-2 rounded-xl bg-stone-100 p-1 sm:inline-grid sm:w-auto">
                <button
                  type="button"
                  onClick={() => setNlpInputMode("audio")}
                  className={`inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold transition ${
                    nlpInputMode === "audio"
                      ? "bg-white text-emerald-800 shadow-sm"
                      : "text-stone-600 hover:text-stone-900"
                  }`}
                >
                  <Mic className="h-4 w-4" />
                  Rekam Suara
                </button>
                <button
                  type="button"
                  onClick={() => setNlpInputMode("text")}
                  className={`inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold transition ${
                    nlpInputMode === "text"
                      ? "bg-white text-emerald-800 shadow-sm"
                      : "text-stone-600 hover:text-stone-900"
                  }`}
                >
                  <FileText className="h-4 w-4" />
                  Ketik Catatan
                </button>
              </div>

              <div className="mt-4 space-y-4">
                {nlpInputMode === "audio" ? (
                  <div className="space-y-3.5 rounded-2xl border border-stone-200 bg-stone-50/70 p-4">
                    <div className="flex flex-col items-center gap-3 sm:flex-row sm:justify-between">
                      {!isRecording ? (
                        <button
                          type="button"
                          onClick={startRecording}
                          className="inline-flex h-14 w-full items-center justify-center gap-2.5 rounded-2xl bg-rose-600 px-6 text-sm font-bold text-white shadow-sm transition hover:bg-rose-700 sm:w-auto"
                        >
                          <Mic className="h-5 w-5" />
                          Tekan untuk Mulai Rekam
                        </button>
                      ) : (
                        <div className="flex w-full flex-wrap items-center gap-2.5">
                          <div className="inline-flex items-center gap-2 rounded-xl bg-rose-100 px-3.5 py-2.5 text-xs font-bold text-rose-800">
                            <span className="h-2.5 w-2.5 animate-ping rounded-full bg-rose-600" />
                            Merekam {String(Math.floor(recordSeconds / 60)).padStart(2, "0")}:
                            {String(recordSeconds % 60).padStart(2, "0")}
                          </div>
                          <button
                            type="button"
                            onClick={togglePauseRecording}
                            className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-xl border border-stone-300 bg-white px-4 py-2 text-xs font-semibold text-stone-800 hover:bg-stone-100 sm:flex-initial"
                          >
                            {isPaused ? (
                              <Play className="h-4 w-4" />
                            ) : (
                              <Pause className="h-4 w-4" />
                            )}
                            {isPaused ? "Lanjut" : "Jeda"}
                          </button>
                          <button
                            type="button"
                            onClick={stopRecording}
                            className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-xl bg-stone-900 px-4 py-2 text-xs font-semibold text-white hover:bg-stone-800 sm:flex-initial"
                          >
                            <Square className="h-3.5 w-3.5 fill-current" />
                            Selesai Rekam
                          </button>
                        </div>
                      )}

                      {audioBlob && !isRecording && (
                        <button
                          type="button"
                          onClick={resetRecording}
                          className="inline-flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-xl border border-stone-200 bg-white px-4 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-100 sm:w-auto"
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          Rekam Ulang
                        </button>
                      )}
                    </div>

                    {audioPreviewUrl && (
                      <div className="rounded-xl border border-stone-200 bg-white p-2.5">
                        <p className="mb-1 text-[11px] font-semibold text-stone-500">
                          Pratinjau Rekaman Anda
                        </p>
                        <audio controls src={audioPreviewUrl} className="h-10 w-full" />
                      </div>
                    )}
                  </div>
                ) : (
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-stone-700">
                      Catatan Laporan Mentoring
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
                      placeholder="Contoh: Alhamdulillah hari ini semua hadir kecuali Farhan. Pemahaman kelompok sangat baik, hanya Bintang yang perlu pendampingan khusus materi adab..."
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-900 outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-100"
                    />
                  </div>
                )}

                <button
                  type="button"
                  disabled={
                    submittingNlp ||
                    (nlpJobId !== null &&
                      (nlpJobStatus === "queued" || nlpJobStatus === "processing"))
                  }
                  onClick={handleSubmitNlp}
                  className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-800 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submittingNlp ||
                  (nlpJobId !== null &&
                    (nlpJobStatus === "queued" || nlpJobStatus === "processing")) ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Send className="h-4 w-4" />
                  )}
                  {submittingNlp
                    ? "Mengirim laporan..."
                    : nlpJobId !== null &&
                        (nlpJobStatus === "queued" || nlpJobStatus === "processing")
                      ? "Sedang merangkum laporan..."
                      : "Rangkum Laporan per Siswa"}
                </button>
              </div>
            </section>

            {/* Panel Cek Ringkasan Laporan per Siswa */}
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
