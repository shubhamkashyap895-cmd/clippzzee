# PyInstaller spec: builds dist/ClipCut/ClipCut.exe (folder build, GPU libs + FFmpeg included)
import glob
import os
import site

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

datas = []
binaries = []

datas += collect_data_files("cv2")
datas += collect_data_files("faster_whisper")  # silero VAD model
datas += collect_data_files("yt_dlp")
binaries += collect_dynamic_libs("ctranslate2")

# NVIDIA cuBLAS / cuDNN DLLs from the pip wheels
for root in site.getsitepackages():
    for d in glob.glob(os.path.join(root, "nvidia", "*", "bin")):
        pkg = os.path.basename(os.path.dirname(d))
        for dll in glob.glob(os.path.join(d, "*.dll")):
            binaries.append((dll, os.path.join("nvidia", pkg, "bin")))

# FFmpeg + FFprobe (build.bat downloads them into ./bin)
for exe in ("ffmpeg.exe", "ffprobe.exe"):
    if os.path.isfile(os.path.join("bin", exe)):
        datas.append((os.path.join("bin", exe), "bin"))

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=collect_submodules("yt_dlp") + ["faster_whisper", "ctranslate2", "onnxruntime"],
    excludes=["tkinter", "matplotlib", "PyQt5", "PyQt6"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ClipCut", console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="ClipCut", upx=False)
