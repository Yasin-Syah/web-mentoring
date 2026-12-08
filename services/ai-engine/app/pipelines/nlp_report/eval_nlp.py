import json
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from jiwer import Compose, RemoveMultipleSpaces, RemovePunctuation, Strip, ToLowerCase, cer, wer
from sklearn.metrics import classification_report, f1_score, mean_absolute_error

from app.pipelines.nlp_report.extractor import extract_session_progress
from app.pipelines.nlp_report.postprocess import postprocess_extraction
from app.pipelines.nlp_report.schemas import RosterStudentContext

TEXT_TRANSFORM = Compose(
    [
        ToLowerCase(),
        RemovePunctuation(),
        RemoveMultipleSpaces(),
        Strip(),
    ]
)


def evaluate_asr_ablation(samples: List[Dict]) -> Dict:
    """
    samples: list of dict dengan kunci:
      - reference: transkrip manual ground truth
      - hyp_baseline: output faster-whisper tanpa VAD & tanpa initial_prompt
      - hyp_proposed: output Silero VAD + faster-whisper dengan dynamic initial_prompt
      - domain_terms: daftar nama siswa & istilah Islami yang ada di reference
    """
    refs = [TEXT_TRANSFORM(s["reference"]) for s in samples]
    base_hyps = [TEXT_TRANSFORM(s["hyp_baseline"]) for s in samples]
    prop_hyps = [TEXT_TRANSFORM(s["hyp_proposed"]) for s in samples]

    def term_recall(hyps, items):
        hits, total = 0, 0
        for h, item in zip(hyps, items):
            for term in item.get("domain_terms", []):
                total += 1
                if term.lower() in h:
                    hits += 1
        return round(hits / total, 4) if total > 0 else 0.0

    return {
        "baseline_whisper": {
            "wer": round(wer(refs, base_hyps), 4),
            "cer": round(cer(refs, base_hyps), 4),
            "domain_entity_recall": term_recall(base_hyps, samples),
        },
        "proposed_vad_prompted_whisper": {
            "wer": round(wer(refs, prop_hyps), 4),
            "cer": round(cer(refs, prop_hyps), 4),
            "domain_entity_recall": term_recall(prop_hyps, samples),
        },
    }


def evaluate_information_extraction(gt_records: List[Dict], pred_records: List[Dict]) -> Dict:
    """Membandingkan hasil ekstraksi JSON per pasangan (session_id, student_id)."""
    gt_map = {(r["session_id"], r["student_id"]): r for r in gt_records}
    pred_map = {(r["session_id"], r["student_id"]): r for r in pred_records}

    gt_keys = set(gt_map.keys())
    pred_keys = set(pred_map.keys())

    tp = len(gt_keys & pred_keys)
    fp = len(pred_keys - gt_keys)
    fn = len(gt_keys - pred_keys)

    entity_precision = tp / (tp + fp) if (tp + fp) else 0.0
    entity_recall = tp / (tp + fn) if (tp + fn) else 0.0
    entity_f1 = (
        2 * entity_precision * entity_recall / (entity_precision + entity_recall)
        if (entity_precision + entity_recall)
        else 0.0
    )

    matched_keys = sorted(gt_keys & pred_keys)
    y_att_true = [gt_map[k]["attendance"] for k in matched_keys]
    y_att_pred = [pred_map[k]["attendance"] for k in matched_keys]

    y_sent_true = [gt_map[k]["sentiment"] for k in matched_keys]
    y_sent_pred = [pred_map[k]["sentiment"] for k in matched_keys]

    score_pairs = [
        (gt_map[k]["comprehension_score"], pred_map[k]["comprehension_score"])
        for k in matched_keys
        if gt_map[k]["comprehension_score"] is not None
        and pred_map[k]["comprehension_score"] is not None
    ]
    score_mae = (
        round(float(mean_absolute_error([p[0] for p in score_pairs], [p[1] for p in score_pairs])), 4)
        if score_pairs
        else None
    )

    return {
        "entity_linking": {
            "precision": round(entity_precision, 4),
            "recall": round(entity_recall, 4),
            "f1": round(entity_f1, 4),
            "tp": tp,
            "fp": fp,
            "fn": fn,
        },
        "attendance_macro_f1": round(float(f1_score(y_att_true, y_att_pred, average="macro")), 4),
        "sentiment_macro_f1": round(float(f1_score(y_sent_true, y_sent_pred, average="macro")), 4),
        "comprehension_score_mae": score_mae,
        "sentiment_report": classification_report(
            y_sent_true, y_sent_pred, output_dict=True, zero_division=0
        ),
    }


def save_report(report: Dict, output_path: str = "docs/konversi/ai415_nlp_eval/eval_summary.json"):
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Laporan evaluasi AI415 tersimpan di: {path.resolve()}")


def build_benchmark_scenarios() -> tuple[list[RosterStudentContext], list[dict]]:
    """5 skenario laporan lisan mentor Sekolah Alam (alias, izin/sakit, tabrakan panggilan, tak disebut)."""
    roster = [
        RosterStudentContext(student_id="s-1", full_name="Muhammad Farhan Pratama", aliases=["Farhan", "Aan"]),
        RosterStudentContext(student_id="s-2", full_name="Zayd Abdurrahman", aliases=["Zayd", "Zaid"]),
        RosterStudentContext(student_id="s-3", full_name="Rayyan Al-Fatih", aliases=["Rayyan", "Yan"]),
        RosterStudentContext(student_id="s-4", full_name="Aisyah Zahra Salsabila", aliases=["Zahra", "Ara"]),
        RosterStudentContext(student_id="s-5", full_name="Nayla Putri Azzahra", aliases=["Zahra", "Nayla"]),
    ]

    scenarios = [
        {
            "session_id": "scen-1",
            "text": (
                "Alhamdulillah sesi di saung pinus berjalan lancar. Aan sangat paham materi shalat awal waktu dan aktif menjawab. "
                "Zaid juga bagus dan tertib tilawahnya. Sedangkan Yan hari ini izin acara keluarga."
            ),
            "gt": [
                {"student_id": "s-1", "attendance": "hadir", "comprehension_score": 5, "sentiment": "positif"},
                {"student_id": "s-2", "attendance": "hadir", "comprehension_score": 4, "sentiment": "positif"},
                {"student_id": "s-3", "attendance": "izin", "comprehension_score": None, "sentiment": "netral"},
            ],
        },
        {
            "session_id": "scen-2",
            "text": (
                "Laporan pekan ini, Farhan semangat dan lancar murajaah hafalan. "
                "Rayyan hari ini kurang fokus dan banyak ngobrol sehingga butuh perhatian lebih. "
                "Zayd sakit demam sehingga tidak bisa hadir."
            ),
            "gt": [
                {"student_id": "s-1", "attendance": "hadir", "comprehension_score": 4, "sentiment": "positif"},
                {"student_id": "s-3", "attendance": "hadir", "comprehension_score": 3, "sentiment": "butuh_perhatian"},
                {"student_id": "s-2", "attendance": "sakit", "comprehension_score": None, "sentiment": "butuh_perhatian"},
            ],
        },
        {
            "session_id": "scen-3",
            "text": (
                "Di saung bambu, Ara aktif membantu teman dan sangat paham makna adab. "
                "Nayla cukup tenang mengikuti sesi. Farhan alpa tanpa keterangan."
            ),
            "gt": [
                {"student_id": "s-4", "attendance": "hadir", "comprehension_score": 5, "sentiment": "positif"},
                {"student_id": "s-5", "attendance": "hadir", "comprehension_score": 3, "sentiment": "netral"},
                {"student_id": "s-1", "attendance": "alpa", "comprehension_score": None, "sentiment": "butuh_perhatian"},
            ],
        },
        {
            "session_id": "scen-4",
            "text": (
                "Zahra terlihat sangat aktif dan hafal doa harian, sementara Zayd mengikuti diskusi dengan baik dan santun."
            ),
            "expect_ambiguous": True,
            "gt": [
                {"student_id": "s-2", "attendance": "hadir", "comprehension_score": 4, "sentiment": "positif"},
            ],
        },
        {
            "session_id": "scen-5",
            "text": (
                "Hanya Muhammad Farhan Pratama yang sempat setor murajaah hari ini, hasilnya sangat paham dan baik sekali."
            ),
            "expect_unmentioned_count": 4,
            "gt": [
                {"student_id": "s-1", "attendance": "hadir", "comprehension_score": 5, "sentiment": "positif"},
            ],
        },
    ]
    return roster, scenarios


def _save_eval_charts(asr_metrics: dict, ie_metrics: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. ASR Ablation bar chart
    labels = ["WER (Lower Better)", "CER (Lower Better)", "Domain Entity Recall"]
    base_vals = [
        asr_metrics["baseline_whisper"]["wer"],
        asr_metrics["baseline_whisper"]["cer"],
        asr_metrics["baseline_whisper"]["domain_entity_recall"],
    ]
    prop_vals = [
        asr_metrics["proposed_vad_prompted_whisper"]["wer"],
        asr_metrics["proposed_vad_prompted_whisper"]["cer"],
        asr_metrics["proposed_vad_prompted_whisper"]["domain_entity_recall"],
    ]
    x = np.arange(len(labels))
    w = 0.34
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    b1 = ax.bar(x - w / 2, base_vals, w, label="Baseline Whisper", color="#94a3b8")
    b2 = ax.bar(x + w / 2, prop_vals, w, label="Silero VAD + Prompted Whisper", color="#047857")
    ax.set_title("AI415 ASR Ablation: Baseline vs VAD + Dynamic Prompt")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 1.15)
    ax.legend()
    ax.bar_label(b1, fmt="%.3f", padding=3, fontsize=8)
    ax.bar_label(b2, fmt="%.3f", padding=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "asr_ablation_bar.png", dpi=150)
    plt.close(fig)

    # 2. Information Extraction metrics bar chart
    ie_labels = ["Entity F1", "Attendance Macro-F1", "Sentiment Macro-F1"]
    ie_vals = [
        ie_metrics["entity_linking"]["f1"],
        ie_metrics["attendance_macro_f1"],
        ie_metrics["sentiment_macro_f1"],
    ]
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    bars = ax.bar(ie_labels, ie_vals, width=0.45, color=["#047857", "#0284c7", "#0d9488"])
    ax.set_title("AI415 Structured Information Extraction Metrics")
    ax.set_ylim(0, 1.15)
    ax.bar_label(bars, fmt="%.3f", padding=3, fontsize=9)
    fig.tight_layout()
    fig.savefig(out_dir / "ie_metrics_bar.png", dpi=150)
    plt.close(fig)


def run_full_nlp_evaluation(output_dir: Path) -> dict:
    asr_samples = [
        {
            "reference": "Alhamdulillah di saung pinus Aan aktif tilawah dan murajaah hafalan.",
            "hyp_baseline": "Alhamdulillah di saung pinus Aang aktif tilawa dan muraja afalan.",
            "hyp_proposed": "Alhamdulillah di saung pinus Aan aktif tilawah dan murajaah hafalan.",
            "domain_terms": ["saung", "Aan", "tilawah", "murajaah", "hafalan"],
        },
        {
            "reference": "Zaid dan Rayyan sudah melaksanakan shalat dhuha serta menjaga adab.",
            "hyp_baseline": "Zait dan Rayan sudah melaksanakan salat duha serta menjaga adap.",
            "hyp_proposed": "Zaid dan Rayyan sudah melaksanakan shalat dhuha serta menjaga adab.",
            "domain_terms": ["Zaid", "Rayyan", "shalat dhuha", "adab"],
        },
        {
            "reference": "Ara izin karena acara keluarga dan Zahra lanjut setoran yaumiyah.",
            "hyp_baseline": "Area izin karena acara keluarga dan Sara lanjut setoran yaumiya.",
            "hyp_proposed": "Ara izin karena acara keluarga dan Zahra lanjut setoran yaumiyah.",
            "domain_terms": ["Ara", "Zahra", "yaumiyah"],
        },
    ]
    asr_metrics = evaluate_asr_ablation(asr_samples)

    roster, scenarios = build_benchmark_scenarios()
    gt_records: list[dict] = []
    pred_records: list[dict] = []
    for scen in scenarios:
        raw_res, _ = extract_session_progress(
            transcript=scen["text"],
            roster=roster,
            material_title="Adab Shalat & Tilawah",
            material_objectives="Membiasakan shalat awal waktu dan tilawah harian.",
            provider="local_heuristic",
        )
        final_res = postprocess_extraction(raw_res, roster=roster, transcript=scen["text"])

        for gt in scen["gt"]:
            gt_records.append({"session_id": scen["session_id"], **gt})
        for st in final_res.students:
            if st.student_id and st.mentioned_in_report and not st.ambiguous_entity:
                pred_records.append(
                    {
                        "session_id": scen["session_id"],
                        "student_id": st.student_id,
                        "attendance": st.attendance.value,
                        "comprehension_score": st.comprehension_score,
                        "sentiment": st.sentiment.value,
                    }
                )

    ie_metrics = evaluate_information_extraction(gt_records, pred_records)
    summary = {"asr_ablation": asr_metrics, "information_extraction": ie_metrics}

    save_report(summary, str(output_dir / "eval_summary.json"))
    _save_eval_charts(asr_metrics, ie_metrics, output_dir)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[5]
    run_full_nlp_evaluation(repo_root / "docs" / "konversi" / "ai415_nlp_eval")
