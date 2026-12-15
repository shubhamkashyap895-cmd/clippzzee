"""Vertical (1080x1920) rendering with FFmpeg. Uses NVENC on NVIDIA GPUs, libx264 otherwise."""
import os
import re
import subprocess
import tempfile

from .env import ffmpeg_path, popen, run
from .subtitles import build_ass

OUT_W, OUT_H = 1080, 1920

LAYOUTS = [
    "Stacked: facecam + gameplay",
    "Gameplay focus + facecam overlay",
    "Full frame fit (blurred background)",
]

_encoder_cache = None


def pick_encoder():
    """('h264_nvenc' | 'libx264', args)"""
    global _encoder_cache
    if _encoder_cache:
        return _encoder_cache
    r = run(
        [ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.2",
         "-c:v", "h264_nvenc", "-f", "null", "-"],
        capture_output=True,
    )
    if r.returncode == 0:
        _encoder_cache = ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr",
                                         "-cq", "22", "-b:v", "0", "-maxrate", "14M", "-bufsize", "28M"])
    else:
        _encoder_cache = ("libx264", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"])
    return _encoder_cache


def _even(v):
    return int(v) // 2 * 2


def filter_graph(layout: str, cam, src_w: int, src_h: int, ass_name=None):
    """Returns (filter_complex string, bottom_margin_px for captions)."""
    bg = ("[bgsrc]scale=108:192:force_original_aspect_ratio=increase,crop=108:192,gblur=sigma=2,"
          f"scale={OUT_W}:{OUT_H},eq=brightness=-0.10[bg]")

    if layout.startswith("Gameplay focus") and cam:
        cx, cy, cw, ch = cam
        cam_w = 400
        g = (
            "[0:v]split=2[gsrc][csrc];"
            f"[gsrc]scale=-2:{OUT_H},crop={OUT_W}:{OUT_H}:'(iw-{OUT_W})*0.5':0[game];"
            f"[csrc]crop={cw}:{ch}:{cx}:{cy},scale={cam_w}:-2[cam];"
            "[game][cam]overlay=28:150[v0]"
        )
        margin_v = 380
    elif layout.startswith("Stacked") and cam:
        cx, cy, cw, ch = cam
        cam_h = min(_even(OUT_W * ch / cw), 760)
        gh = _even(OUT_W * src_h / src_w)
        block = cam_h + gh
        y0 = _even(max(0, (OUT_H - block) // 2))
        g = (
            "[0:v]split=3[bgsrc][csrc][gsrc];"
            f"{bg};"
            f"[csrc]crop={cw}:{ch}:{cx}:{cy},scale={OUT_W}:{cam_h}:force_original_aspect_ratio=increase,"
            f"crop={OUT_W}:{cam_h}[cam];"
            f"[gsrc]scale={OUT_W}:{gh}[game];"
            f"[bg][cam]overlay=0:{y0}[t1];[t1][game]overlay=0:{y0 + cam_h}[v0]"
        )
        bottom = OUT_H - (y0 + block)
        margin_v = max(70, bottom // 2 - 45)
    else:  # fit
        gh = _even(OUT_W * src_h / src_w)
        y0 = _even((OUT_H - gh) // 2)
        g = (
            "[0:v]split=2[bgsrc][gsrc];"
            f"{bg};"
            f"[gsrc]scale={OUT_W}:{gh}[game];"
            f"[bg][game]overlay=0:{y0}[v0]"
        )
        margin_v = 420

    if ass_name:
        g += f";[v0]ass={ass_name},format=yuv420p[v]"
    else:
        g += ";[v0]format=yuv420p[v]"
    return g, margin_v


def render_clip(video, src_w, src_h, start, end, out_path, layout, cam, words=None,
                subtitles=True, still_at=None, progress=lambda f: None, image=None):
    """Render one clip. still_at: seconds into the clip -> write a single PNG frame instead of a video."""
    tmp = tempfile.mkdtemp(prefix="sf_render_")
    ass_name = None
    # margin needs the graph first; build once without subs to get margin, then again with subs.
    _, margin_v = filter_graph(layout, cam, src_w, src_h, None)
    if subtitles and words:
        ass_name = "subs.ass"
        with open(os.path.join(tmp, ass_name), "w", encoding="utf-8") as f:
            f.write(build_ass(words, start, end, margin_v=margin_v))
    graph, _ = filter_graph(layout, cam, src_w, src_h, ass_name)

    dur = max(end - start, 0.5)
    cmd = [ffmpeg_path(), "-y", "-v", "error", "-nostats", "-progress", "pipe:1"]
    if image:  # preview: lay out a single already-grabbed frame
        cmd += ["-loop", "1", "-framerate", "30", "-t", f"{dur:.3f}", "-i", os.path.abspath(image)]
    else:
        cmd += ["-ss", f"{start:.3f}", "-i", os.path.abspath(video), "-t", f"{dur:.3f}"]
    cmd += ["-filter_complex", graph, "-map", "[v]"]
    if still_at is not None:
        cmd += ["-ss", f"{min(still_at, dur - 0.1):.3f}", "-frames:v", "1", out_path]
    else:
        _, enc = pick_encoder()
        cmd += ["-map", "0:a?", *enc, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_path]

    p = popen(cmd, cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
              text=True, encoding="utf-8", errors="replace")
    tail = []
    for line in p.stdout:
        m = re.match(r"out_time_(?:us|ms)=(\d+)", line)
        if m:
            progress(min(int(m.group(1)) / 1e6 / dur, 1.0))
        else:
            tail.append(line.strip())
            tail = tail[-8:]
    p.wait()
    if p.returncode != 0:
        raise RuntimeError("FFmpeg failed:\n" + "\n".join(t for t in tail if t and "=" not in t[:12]))
    return out_path
