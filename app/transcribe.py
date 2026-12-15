"""Audio extraction and word-level transcription (faster-whisper, CUDA with CPU fallback)."""
import os
import wave

import numpy as np

from .env import ffmpeg_path, run

SR = 16000


def extract_audio(video: str, wav_path: str, sr: int = SR) -> None:
    r = run(
        [ffmpeg_path(), "-y", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", str(sr),
         "-c:a", "pcm_s16le", wav_path],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError("Audio extraction failed:\n" + r.stderr[-500:])


def load_wav(path: str) -> np.ndarray:
    with wave.open(path, "rb") as w:
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _run_model(model, wav_path, duration, progress):
    segments_iter, info = model.transcribe(
        wav_path,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        beam_size=1,
        condition_on_previous_text=False,
    )
    out = []
    for seg in segments_iter:
        words = [
            {"w": w.word.strip(), "s": float(w.start), "e": float(w.end)}
            for w in (seg.words or [])
            if w.word.strip()
        ]
        out.append({"start": float(seg.start), "end": float(seg.end), "text": seg.text.strip(), "words": words})
        if duration:
            progress(min(seg.end / duration, 1.0), "Transcribing")
    return out, info.language


def transcribe(wav_path: str, model_name: str, duration: float, progress=lambda f, m: None):
    """Returns (segments, language, device_used)."""
    from faster_whisper import WhisperModel

    try:
        import ctranslate2

        has_gpu = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        has_gpu = False

    if has_gpu:
        try:
            model = WhisperModel(model_name, device="cuda", compute_type="float16")
            segs, lang = _run_model(model, wav_path, duration, progress)
            return segs, lang, "GPU (CUDA)"
        except Exception as e:  # missing CUDA libs / out of memory -> CPU
            progress(0.0, f"GPU unavailable ({type(e).__name__}), using CPU")

    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
    segs, lang = _run_model(model, wav_path, duration, progress)
    return segs, lang, "CPU"
