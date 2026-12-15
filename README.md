# ClipCut

Desktop app (Windows, NVIDIA GPU) that finds the best moments in a long stream/VOD and exports them as
1080x1920 vertical clips, with optional word-by-word subtitles and a layout that keeps gameplay and facecam both visible.

## Use it
1. Paste a YouTube link (past stream/VOD) or pick a local video, click **Find best clips**.
2. Pick a clip in the list: the left panel shows exactly how the vertical result will look.
3. Choose **Layout**, **Facecam** (auto-detect or a corner), toggle **Subtitles**, trim Start/End if you like.
4. Tick the clips you want and click **Export selected**.

Layouts: stacked (facecam on top, gameplay below, blurred background), gameplay focus with a facecam overlay,
or the full frame fitted over a blurred background.

## Build the .exe (on Windows)
Install Python 3.10-3.12, then double-click `build.bat`. The result is `dist\ClipCut\ClipCut.exe`
(a folder build, roughly 1.5-2.5 GB because it bundles the NVIDIA CUDA libraries and FFmpeg; zip the whole folder to share it).

No Windows dev machine? Push this folder to a GitHub repo and run the **Build Windows app** workflow (Actions tab);
it produces `ClipCut-windows.zip` as a download.

## Disk space and download size
ClipCut never downloads the whole stream. For a YouTube link it fetches only the audio (a few MB per hour) to find clips,
reads single frames straight from the stream for previews and facecam detection, and on export downloads only the seconds
of each chosen clip, which are deleted after rendering. Local video files are used in place.
A stream that is still live must finish (and be processed by YouTube) first.

## GPU notes
- Needs an NVIDIA GPU with a recent driver. Speech recognition uses CUDA via faster-whisper; encoding uses NVENC (h264_nvenc).
- No NVIDIA GPU or no driver: it falls back to CPU automatically (much slower transcription, libx264 encoding).
- Model guide: `small` ~2 GB VRAM, `medium` ~5 GB, `large-v3` ~10 GB.

## Fast vs Smart analysis
**Fast** (default) finds clips from the audio only: loud peaks, sustained energy, reactions. It takes about a minute even
on a long stream and gives no subtitles. **Smart** also reads the speech (needed for subtitles) but is much slower on a CPU.

## How clips are chosen
Fully offline heuristics: loudness peaks and sustained energy, a strong opening, speech density, silence penalty,
excitement/laughter/reaction words in the transcript, and clean sentence boundaries. Treat the list as suggestions
and trim/untick as needed.

## Limits
- Facecam auto-detect finds real faces in a corner; avatars/VTuber models need a manual corner preset.
- Only publish content you own or have permission to reuse.
