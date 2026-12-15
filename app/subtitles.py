"""Word-by-word highlighted captions as an ASS subtitle file (burned in with FFmpeg)."""
import re

PLAY_W, PLAY_H = 1080, 1920
HIGHLIGHT = "&H0000E5FF&"  # ASS is BGR: this is a warm yellow


def _t(sec: float) -> str:
    sec = max(sec, 0.0)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _clean(w: str) -> str:
    return re.sub(r"[{}\\]", "", w).upper()


def build_ass(words, clip_start, clip_end, margin_v=300, font="Arial", size=78, max_words=3) -> str:
    """words: [{'w','s','e'}] in source time. Output times are relative to clip_start."""
    ws = [w for w in words if w["s"] >= clip_start - 0.05 and w["e"] <= clip_end + 0.3]

    groups, cur = [], []
    for w in ws:
        if cur and (len(cur) >= max_words or w["s"] - cur[-1]["e"] > 0.7 or cur[-1]["w"].endswith((".", "!", "?"))):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {PLAY_W}
PlayResY: {PLAY_H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,7,2,2,70,70,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for gi, g in enumerate(groups):
        next_group_start = groups[gi + 1][0]["s"] - clip_start if gi + 1 < len(groups) else None
        for i, w in enumerate(g):
            start = w["s"] - clip_start
            if i + 1 < len(g):
                end = g[i + 1]["s"] - clip_start
            else:
                end = min(w["e"] + 0.15, clip_end - clip_start)
                if next_group_start is not None:
                    end = min(end, next_group_start)  # never overlap the next caption group
            if end <= start:
                end = start + 0.12
            parts = []
            for j, x in enumerate(g):
                txt = _clean(x["w"])
                parts.append(f"{{\\c{HIGHLIGHT}}}{txt}{{\\c&HFFFFFF&}}" if j == i else txt)
            lines.append(f"Dialogue: 0,{_t(start)},{_t(end)},Default,,0,0,0,,{' '.join(parts)}")
    return head + "\n".join(lines) + "\n"
