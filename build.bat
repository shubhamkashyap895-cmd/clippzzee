@echo off
REM Builds dist\ClipCut\ClipCut.exe  (needs Python 3.10-3.12 on PATH, internet, ~6 GB free disk)
setlocal
cd /d "%~dp0"

if not exist .venv (
  python -m venv .venv || goto :err
)
call .venv\Scripts\activate.bat || goto :err
python -m pip install --upgrade pip || goto :err
pip install -r requirements.txt pyinstaller || goto :err

if not exist bin\ffmpeg.exe (
  echo Downloading FFmpeg...
  powershell -NoProfile -Command "Invoke-WebRequest 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile ff.zip; Expand-Archive ff.zip -DestinationPath ffx -Force; New-Item -ItemType Directory bin -Force | Out-Null; Get-ChildItem ffx -Recurse -Include ffmpeg.exe,ffprobe.exe | Copy-Item -Destination bin; Remove-Item ff.zip; Remove-Item ffx -Recurse -Force" || goto :err
)

pyinstaller --noconfirm --clean ClipCut.spec || goto :err
echo.
echo Done. Run: dist\ClipCut\ClipCut.exe
exit /b 0

:err
echo.
echo Build failed. See the messages above.
exit /b 1
