"""Heuristic 'is this a good clip?' scoring. Runs fully offline.

Signals per candidate window:
  - loudness (mean / peak / share of loud frames)  -> shouting, laughter, hype
  - opening hook (energy in the first seconds)
  - speech density (words per second) and silence ratio
  - transcript cues: '!' '?' hype words, laughter, reactions
  - clean boundaries: starts at a sentence start, ends on a sentence end
"""
import re

import numpy as np

HOP = 0.5  # seconds per energy frame

HYPE = {
    "wow", "omg", "insane", "crazy", "no way", "what", "oh my god", "let's go", "lets go", "clutch",
    "unbelievable", "holy", "dude", "bro", "yes", "yesss", "nooo", "no no", "he's cracked", "cracked",
    "nice", "gg", "ace", "won", "win", "dead", "dying", "bruh", "what the", "are you kidding",
    "oh my", "actually", "literally", "unreal", "sick", "disgusting", "lets goo",
}
LAUGH = ("haha", "hahaha", "lol", "lmao", "ahaha", "hehe", "laugh")


def energy_curve(audio: np.ndarray, sr: int = 16000) -> np.ndarray:
    n = int(sr * HOP)
    m = len(audio) // n
    if m == 0:
        return np.zeros(1, dtype=np.float32)
    frames = audio[: m * n].reshape(m, n)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-10)
    db = 20 * np.log10(rms + 1e-6)
    z = (db - np.median(db)) / (db.std() + 1e-6)
    return z.astype(np.float32)


def energy_curve_wav(path: str) -> np.ndarray:
    """Same as energy_curve but streams the WAV in 60 s blocks (long streams don't need much RAM)."""
    import wave

    parts = []
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = int(sr * HOP)
        block = n * 120
        while True:
            raw = w.readframes(block)
            if not raw:
                break
            a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            m = len(a) // n
            if m:
                parts.append(np.sqrt((a[: m * n].reshape(m, n) ** 2).mean(axis=1) + 1e-10))
    if not parts:
        return np.zeros(1, dtype=np.float32)
    db = 20 * np.log10(np.concatenate(parts) + 1e-6)
    return ((db - np.median(db)) / (db.std() + 1e-6)).astype(np.float32)


def _text_features(text: str, dur: float):
    t = text.lower()
    excl = t.count("!")
    ques = t.count("?")
    hype = sum(1 for h in HYPE if h in t)
    laugh = sum(t.count(l) for l in LAUGH)
    words = len(t.split())
    return excl, ques, hype, laugh, words


def _score_window(z, s, e, segs_text):
    a, b = int(s / HOP), max(int(e / HOP), int(s / HOP) + 1)
    w = z[a:b]
    if len(w) == 0:
        return -9.0
    dur = e - s
    mean_z = float(w.mean())
    p90 = float(np.percentile(w, 90))
    hot = float((w > 1.0).mean())
    silent = float((w < -0.8).mean())
    hook = float(z[a : a + 6].mean()) if len(z[a : a + 6]) else 0.0
    excl, ques, hype, laugh, words = _text_features(segs_text, dur)
    wps = words / dur if dur else 0.0

    score = (
        1.0 * mean_z
        + 0.8 * p90
        + 1.6 * hot
        + 0.6 * hook
        - 1.4 * silent
        + 0.35 * min(excl / (dur / 10 + 1e-6), 4)
        + 0.15 * min(ques / (dur / 10 + 1e-6), 3)
        + 0.30 * min(hype, 6)
        + 0.40 * min(laugh, 4)
        + 0.5 * min(wps / 3.0, 1.0)
    )
    # Mild preference for ~25-45s
    score -= 0.012 * abs(dur - 35)
    stripped = segs_text.strip()
    if stripped and stripped[-1] in ".!?":
        score += 0.25
    if stripped and stripped[0].isupper():
        score += 0.15
    return score


def _overlap(a, b):
    inter = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    short = min(a[1] - a[0], b[1] - b[0])
    return inter / short if short > 0 else 0.0


def find_clips(segments, z, duration, min_len=20.0, max_len=55.0, top_n=12):
    """z: energy curve from energy_curve_wav() / energy_curve()."""
    if not segments:  # no speech found: fall back to pure-audio windows
        step = 5.0
        segments = [
            {"start": t, "end": min(t + step, duration), "text": "", "words": []}
            for t in np.arange(0, max(duration - 1, 1), step)
        ]

    cands = []
    n = len(segments)
    for i in range(n):
        start = segments[i]["start"]
        text = ""
        for j in range(i, n):
            end = segments[j]["end"]
            text += " " + segments[j]["text"]
            d = end - start
            if d > max_len:
                break
            if d >= min_len:
                cands.append((start, end, text.strip()))
    if not cands:  # short video / sparse speech: take the whole thing in chunks
        s = 0.0
        while s < duration - 3:
            e = min(s + max_len, duration)
            cands.append((s, e, " ".join(x["text"] for x in segments if s <= x["start"] < e)))
            s = e

    scored = [(_score_window(z, s, e, t), s, e, t) for s, e, t in cands]
    if not scored:
        return []
    raw = np.array([x[0] for x in scored])
    lo, hi = raw.min(), raw.max()
    scored.sort(key=lambda x: x[0], reverse=True)

    picked = []
    for sc, s, e, t in scored:
        if any(_overlap((s, e), (p["start"], p["end"])) > 0.3 for p in picked):
            continue
        pad_s = max(0.0, s - 0.25)
        pad_e = min(duration, e + 0.4)
        norm = 100.0 * (sc - lo) / (hi - lo + 1e-9)
        picked.append(
            {"start": pad_s, "end": pad_e, "score": round(float(norm), 1), "text": re.sub(r"\s+", " ", t).strip()}
        )
        if len(picked) >= top_n:
            break
    return picked
