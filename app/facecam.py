"""Facecam detection (OpenCV Haar faces, accepted only in corner regions) + manual presets."""
import os
import tempfile

import cv2
import numpy as np

from .env import ffmpeg_path, run

PRESETS = ["Auto-detect", "Bottom left", "Bottom right", "Top left", "Top right", "No facecam"]


def grab_frame(video: str, t: float, out_png: str) -> bool:
    r = run(
        [ffmpeg_path(), "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", out_png],
        capture_output=True,
    )
    return r.returncode == 0 and os.path.isfile(out_png)


def _even(v):
    return int(v) // 2 * 2


def detect_facecam(grab, duration: float, W: int, H: int):
    """grab(t, out_png) -> bool reads one frame. Returns (rect | None, preview_png). rect = (x, y, w, h) in source pixels."""
    tmp = tempfile.mkdtemp(prefix="sf_cam_")
    try:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    except Exception:
        cascade = None
    if cascade is None or cascade.empty():  # face model missing: skip auto-detect, never block the app
        return None, None
    found = []  # (cx, cy, fw, fh, quadrant) in source pixels
    preview = None
    for k, frac in enumerate(np.linspace(0.06, 0.94, 10)):
        png = os.path.join(tmp, f"f{k}.png")
        if not grab(duration * frac, png):
            continue
        img = cv2.imread(png)
        if img is None:
            continue
        if preview is None:
            preview = png
        ih, iw = img.shape[:2]
        scale = 960.0 / iw if iw > 960 else 1.0
        small = cv2.resize(img, None, fx=scale, fy=scale) if scale != 1.0 else img
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        sh, sw = gray.shape[:2]
        faces = cascade.detectMultiScale(gray, 1.1, 6, minSize=(int(sw * 0.03), int(sw * 0.03)))
        for (x, y, w, h) in faces:
            fx, fy = (x + w / 2) / sw, (y + h / 2) / sh  # 0..1
            if (fx < 0.36 or fx > 0.64) and (fy < 0.36 or fy > 0.64):  # corners only
                found.append((fx * W, fy * H, w / sw * W, h / sh * H, (fx > 0.5, fy > 0.5)))
    if len(found) < 2:
        return None, preview

    quads = [f[4] for f in found]
    best = max(set(quads), key=quads.count)
    sel = [f for f in found if f[4] == best]
    if len(sel) < 2:
        return None, preview

    cx = float(np.median([f[0] for f in sel]))
    cy = float(np.median([f[1] for f in sel]))
    fw = float(np.median([f[2] for f in sel]))
    fh = float(np.median([f[3] for f in sel]))

    # A facecam overlay is usually a box around the face: expand, then snap to nearby frame edges.
    rw = min(fw * 2.6, W * 0.45)
    rh = min(fh * 2.6, H * 0.55)
    x0, y0 = cx - rw / 2, cy - rh / 2
    x1, y1 = x0 + rw, y0 + rh
    snap_x, snap_y = W * 0.07, H * 0.07
    if x0 < snap_x:
        x0 = 0
    if y0 < snap_y:
        y0 = 0
    if x1 > W - snap_x:
        x1 = W
    if y1 > H - snap_y:
        y1 = H
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(W, x1), min(H, y1)
    rect = (_even(x0), _even(y0), _even(x1 - x0), _even(y1 - y0))
    if rect[2] < 64 or rect[3] < 64:
        return None, preview
    return rect, preview


def preset_rect(choice: str, auto_rect, W: int, H: int, size_pct: int = 24):
    """Facecam rect for a UI choice, or None for no facecam."""
    if choice == "No facecam":
        return None
    if choice == "Auto-detect":
        return auto_rect
    w = _even(W * size_pct / 100.0)
    h = _even(min(w * 0.75, H * 0.5))
    x = 0 if "left" in choice else W - w
    y = 0 if "Top" in choice else H - h
    return (_even(x), _even(y), w, h)
