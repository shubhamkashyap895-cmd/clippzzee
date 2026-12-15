"""Video sources. A YouTube link is never downloaded in full:
  - analysis uses a small audio-only download,
  - single frames (facecam detection, previews) are read straight from the stream,
  - export downloads only the seconds of each chosen clip.
Local files are used in place.
"""
import glob
import os
import re

from .env import ffmpeg_path, probe, run

FMT_VIDEO = "bv*[vcodec^=avc1][height<=1080]/bv*[height<=1080]/b[height<=1080]/b"
FMT_CLIP = "bv*[vcodec^=avc1][height<=1080]+ba[ext=m4a]/b[ext=mp4][height<=1080]/bv*[height<=1080]+ba/b"
FMT_AUDIO = "worstaudio/ba"


def _grab(src, t, out, user_agent=None):
    cmd = [ffmpeg_path(), "-y", "-v", "error"]
    if user_agent:
        cmd += ["-user_agent", user_agent]
    cmd += ["-ss", f"{max(t, 0):.2f}", "-i", src, "-frames:v", "1", out]
    try:
        r = run(cmd, capture_output=True, timeout=120)
    except Exception:
        return False
    return r.returncode == 0 and os.path.isfile(out)


class LocalSource:
    kind = "local"

    def __init__(self, path):
        self.path = path
        self.info = probe(path)

    def frame(self, t, out):
        return _grab(self.path, t, out)

    def audio_for_analysis(self, workdir, progress):
        return self.path

    def clip_file(self, start, end, workdir, progress):
        return self.path, 0.0  # (file, source-time of the file's 0:00)

    def cleanup_clip(self, path):
        pass


class RemoteSource:
    kind = "remote"

    def __init__(self, page_url):
        self.page_url = page_url
        self.resolve()

    def _opts(self, **kw):
        o = {"quiet": True, "no_warnings": True, "noplaylist": True, "ffmpeg_location": ffmpeg_path()}
        o.update(kw)
        return o

    def resolve(self):
        import yt_dlp

        with yt_dlp.YoutubeDL(self._opts(format=FMT_VIDEO)) as y:
            d = y.extract_info(self.page_url, download=False)
        if d.get("is_live") or d.get("live_status") in ("is_live", "is_upcoming"):
            raise RuntimeError(
                "This stream is still live (or hasn't started). Wait until it has ended and YouTube has "
                "finished processing it, then try again."
            )
        self.id = d["id"]
        self.title = d.get("title", "")
        self.video_url = d.get("url") or d["requested_formats"][0]["url"]
        self.ua = (d.get("http_headers") or {}).get("User-Agent")
        self.info = {
            "width": int(d.get("width") or 1920),
            "height": int(d.get("height") or 1080),
            "duration": float(d["duration"]),
            "fps": float(d.get("fps") or 30),
        }

    def frame(self, t, out):
        if _grab(self.video_url, t, out, self.ua):
            return True
        self.resolve()  # stream links expire after a few hours: refresh once and retry
        return _grab(self.video_url, t, out, self.ua)

    def audio_for_analysis(self, workdir, progress):
        import yt_dlp

        def hook(d):
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                if total:
                    progress(d["downloaded_bytes"] / total, "Downloading audio only (small)")

        opts = self._opts(format=FMT_AUDIO, outtmpl=os.path.join(workdir, "audio_%(id)s.%(ext)s"),
                          progress_hooks=[hook])
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(self.page_url, download=True)
            return y.prepare_filename(info)

    def clip_file(self, start, end, workdir, progress):
        """Download just [start-2s, end+1s] of the video. Returns (file, source-time of its 0:00)."""
        import yt_dlp
        from yt_dlp.utils import download_range_func

        s0 = max(0.0, start - 2.0)
        e0 = min(self.info["duration"], end + 1.0)
        stem = os.path.join(workdir, f"seg_{self.id}_{int(s0)}_{int(e0)}")

        def hook(d):
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                if total:
                    progress(d["downloaded_bytes"] / total, "Downloading clip")

        opts = self._opts(
            format=FMT_CLIP, merge_output_format="mp4", outtmpl=stem + ".%(ext)s",
            download_ranges=download_range_func(None, [(s0, e0)]), force_keyframes_at_cuts=True,
            progress_hooks=[hook],
        )
        with yt_dlp.YoutubeDL(opts) as y:
            y.extract_info(self.page_url, download=True)
        files = sorted(glob.glob(stem + ".*"), key=os.path.getmtime)
        files = [f for f in files if not f.endswith((".part", ".ytdl"))]
        if not files:
            raise RuntimeError("Could not download this part of the video.")
        return files[-1], s0

    def cleanup_clip(self, path):
        try:
            os.remove(path)
        except OSError:
            pass


def make_source(text: str):
    text = text.strip().strip('"')
    if re.match(r"https?://", text):
        return RemoteSource(text)
    if not os.path.isfile(text):
        raise FileNotFoundError(f"File not found: {text}")
    return LocalSource(text)
