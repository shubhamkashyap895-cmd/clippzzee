"""Runtime environment helpers: bundled FFmpeg lookup, CUDA DLL setup, subprocess wrapper."""
import glob
import json
import os
import shutil
import subprocess
import sys

IS_WIN = sys.platform == "win32"
EXE = ".exe" if IS_WIN else ""


def base_dir() -> str:
    """Folder that holds bundled resources (PyInstaller's _internal dir, or the project root)."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setup_cuda_dlls() -> None:
    """Make cuBLAS / cuDNN DLLs (pip 'nvidia-*' wheels, or bundled copies) loadable on Windows."""
    if not IS_WIN:
        return
    roots = [base_dir()]
    try:
        import site

        roots += site.getsitepackages()
    except Exception:
        pass
    for root in roots:
        for d in glob.glob(os.path.join(root, "nvidia", "*", "bin")):
            try:
                os.add_dll_directory(d)
            except Exception:
                pass
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


def _find_tool(name: str) -> str:
    exe_dir = os.path.dirname(sys.executable)
    for folder in (
        os.path.join(base_dir(), "bin"),
        os.path.join(exe_dir, "bin"),
        os.path.join(exe_dir, "_internal", "bin"),
    ):
        p = os.path.join(folder, name + EXE)
        if os.path.isfile(p):
            return p
    return shutil.which(name) or name


def ffmpeg_path() -> str:
    return _find_tool("ffmpeg")


def ffprobe_path() -> str:
    return _find_tool("ffprobe")


def run(cmd, **kw):
    """subprocess.run without flashing a console window on Windows."""
    if IS_WIN:
        kw.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
    return subprocess.run(cmd, **kw)


def popen(cmd, **kw):
    if IS_WIN:
        kw.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
    return subprocess.Popen(cmd, **kw)


def probe(path: str) -> dict:
    """Return width, height, duration, fps of the first video stream."""
    r = run(
        [
            ffprobe_path(), "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate:format=duration",
            "-of", "json", path,
        ],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError("Could not read video info:\n" + r.stderr[-500:])
    data = json.loads(r.stdout)
    st = data["streams"][0]
    num, _, den = st.get("r_frame_rate", "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    return {
        "width": int(st["width"]),
        "height": int(st["height"]),
        "duration": float(data["format"]["duration"]),
        "fps": fps,
    }
