"""High-level analysis and export pipelines (run on worker threads)."""
import os
import shutil
import time

from . import facecam as fc
from .render import render_clip
from .scoring import energy_curve_wav, find_clips
from .sources import make_source
from .transcribe import extract_audio, transcribe


def _sub(progress, lo, hi):
    """Map a 0..1 sub-progress into the [lo, hi] slice of overall progress."""
    return lambda f, m="": progress(lo + (hi - lo) * max(0.0, min(f, 1.0)), m)


def analyze(src, model, min_len, max_len, top_n, workdir, progress):
    shutil.rmtree(workdir, ignore_errors=True)  # clear leftovers from earlier runs
    os.makedirs(workdir, exist_ok=True)

    progress(0.0, "Reading video info")
    source = make_source(src)
    info = source.info

    fast = not model  # no speech model chosen -> audio-only analysis (much faster, no subtitles)

    audio_in = source.audio_for_analysis(workdir, _sub(progress, 0.02, 0.30 if fast else 0.14))
    progress(0.30 if fast else 0.14, "Preparing audio")
    wav = os.path.join(workdir, "audio.wav")
    extract_audio(audio_in, wav, sr=8000 if fast else 16000)
    if source.kind == "remote":
        os.remove(audio_in)  # the audio download is no longer needed

    z = energy_curve_wav(wav)
    if fast:
        segments, lang, device = [], "-", "audio-only analysis"
        progress(0.7, "Scoring loud moments")
    else:
        segments, lang, device = transcribe(wav, model, info["duration"], _sub(progress, 0.16, 0.88))
    os.remove(wav)

    progress(0.89, "Scoring moments")
    clips = find_clips(segments, z, info["duration"], min_len, max_len, top_n)
    if fast:
        for c in clips:
            c["text"] = "High-energy moment (loud / reaction peak)"

    progress(0.93, "Looking for facecam")
    rect, _ = fc.detect_facecam(source.frame, info["duration"], info["width"], info["height"])
    progress(1.0, "Done")

    words = [w for s in segments for w in s["words"]]
    return {"source": source, "info": info, "clips": clips, "words": words,
            "language": lang, "device": device, "cam": rect}


def export(source, clips, words, outdir, layout, cam, with_subs, both, progress, workdir):
    """clips: [{'start','end'}]. Downloads only each clip's own seconds, renders, then deletes the piece."""
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(workdir, exist_ok=True)
    info = source.info
    stamp = time.strftime("%Y%m%d_%H%M%S")
    variants = [True, False] if (with_subs and both) else [with_subs]
    n = len(clips)
    out = []
    for i, c in enumerate(clips, 1):
        base_p = (i - 1) / n

        def p(frac, msg, base_p=base_p):
            progress(base_p + frac / n, msg)

        path, base = source.clip_file(c["start"], c["end"], workdir, lambda f, m="": p(0.35 * f, f"Clip {i} of {n}: {m}"))
        try:
            local_words = [
                {"w": w["w"], "s": w["s"] - base, "e": w["e"] - base}
                for w in words if c["start"] - 1 <= w["s"] <= c["end"] + 1
            ]
            for k, subs in enumerate(variants):
                suffix = "_nosubs" if (with_subs and not subs) else ""
                dest = os.path.join(outdir, f"clip_{stamp}_{i:02d}{suffix}.mp4")
                lo = 0.35 + 0.65 * k / len(variants)
                hi = 0.35 + 0.65 * (k + 1) / len(variants)
                render_clip(path, info["width"], info["height"], c["start"] - base, c["end"] - base, dest,
                            layout, cam, words=local_words, subtitles=subs,
                            progress=lambda f, lo=lo, hi=hi: p(lo + (hi - lo) * f, f"Clip {i} of {n}: rendering"))
                out.append(dest)
        finally:
            source.cleanup_clip(path)
    progress(1.0, f"Exported {n} clip(s)")
    return out
