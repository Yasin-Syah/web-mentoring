from pathlib import Path
import shutil
import subprocess
from typing import Any
import uuid
import wave

import numpy as np


def _resolve_ffmpeg_exe() -> str:
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "ffmpeg tidak ditemukan pada PATH dan imageio-ffmpeg gagal dimuat."
        ) from exc


def convert_to_wav_16k_mono(input_path: Path, output_wav_path: Path) -> Path:
    """Convert uploaded audio (.webm/.ogg/.m4a/.wav) to 16kHz Mono PCM WAV using ffmpeg."""
    output_wav_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = _resolve_ffmpeg_exe()
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        str(input_path),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_wav_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not output_wav_path.exists():
        raise RuntimeError(f"Konversi audio ffmpeg gagal: {proc.stderr.strip()}")
    return output_wav_path


def _read_pcm16_wav(wav_path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(wav_path), "rb") as wf:
        sample_rate = wf.getframerate()
        n_channels = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    audio = np.frombuffer(raw, dtype=np.int16)
    if n_channels > 1:
        audio = audio.reshape(-1, n_channels)[:, 0]
    return audio, sample_rate


def _write_pcm16_wav(wav_path: Path, samples: np.ndarray, sample_rate: int = 16000) -> Path:
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.astype(np.int16).tobytes())
    return wav_path


def apply_silero_vad(wav_path: Path, clean_wav_path: Path) -> tuple[Path, dict[str, Any]]:
    """Run Silero VAD to strip silence/wind segments, with energy-based VAD fallback offline."""
    audio_i16, sr = _read_pcm16_wav(wav_path)
    total_sec = round(len(audio_i16) / max(1, sr), 2)
    if len(audio_i16) == 0:
        _write_pcm16_wav(clean_wav_path, audio_i16, sr)
        return clean_wav_path, {"vad_backend": "empty", "original_sec": 0.0, "kept_sec": 0.0}

    # Try Silero VAD from local torch hub cache if already available (no forced network block)
    try:
        import torch

        hub_dir = Path(torch.hub.get_dir())
        cached = list(hub_dir.glob("*silero-vad*"))
        if cached:
            model, utils = torch.hub.load(
                repo_or_dir=str(cached[0]),
                source="local",
                model="silero_vad",
                trust_repo=True,
            )
            get_speech_timestamps = utils[0]
            audio_f32 = torch.from_numpy(audio_i16.astype(np.float32) / 32768.0)
            timestamps = get_speech_timestamps(audio_f32, model, sampling_rate=sr)
            if timestamps:
                kept = np.concatenate([audio_i16[ts["start"] : ts["end"]] for ts in timestamps])
                _write_pcm16_wav(clean_wav_path, kept, sr)
                kept_sec = round(len(kept) / max(1, sr), 2)
                return clean_wav_path, {
                    "vad_backend": "silero_vad",
                    "original_sec": total_sec,
                    "kept_sec": kept_sec,
                    "segments": len(timestamps),
                }
    except Exception:
        pass

    # Fallback: RMS frame energy VAD (30ms frames, keep active frames + 150ms padding)
    frame_len = max(1, int(sr * 0.03))
    n_frames = len(audio_i16) // frame_len
    if n_frames == 0:
        _write_pcm16_wav(clean_wav_path, audio_i16, sr)
        return clean_wav_path, {"vad_backend": "energy_passthrough", "original_sec": total_sec, "kept_sec": total_sec}

    trimmed = audio_i16[: n_frames * frame_len].reshape(n_frames, frame_len).astype(np.float32) / 32768.0
    rms = np.sqrt(np.mean(trimmed * trimmed, axis=1))
    noise_floor = float(np.percentile(rms, 15))
    threshold = max(0.008, noise_floor * 2.2)
    active = rms > threshold

    # Pad 5 frames (~150ms) around active speech
    padded = active.copy()
    for offset in range(1, 6):
        padded[:-offset] |= active[offset:]
        padded[offset:] |= active[:-offset]

    kept_frames = audio_i16[: n_frames * frame_len].reshape(n_frames, frame_len)[padded]
    kept = kept_frames.reshape(-1) if len(kept_frames) > 0 else audio_i16
    _write_pcm16_wav(clean_wav_path, kept, sr)
    kept_sec = round(len(kept) / max(1, sr), 2)
    return clean_wav_path, {
        "vad_backend": "rms_energy_vad",
        "original_sec": total_sec,
        "kept_sec": kept_sec,
        "segments": int(np.sum(padded)),
    }


def prepare_audio_for_asr(input_path: str | Path, output_dir: str | Path) -> tuple[Path, dict[str, Any]]:
    """Full audio preprocessing: ffmpeg 16kHz Mono PCM -> Silero/Energy VAD."""
    src = Path(input_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{src.stem}_{uuid.uuid4().hex[:6]}"
    raw_wav = out_dir / f"{stem}_16k.wav"
    clean_wav = out_dir / f"{stem}_vad.wav"

    convert_to_wav_16k_mono(src, raw_wav)
    _, vad_meta = apply_silero_vad(raw_wav, clean_wav)
    return clean_wav, vad_meta
