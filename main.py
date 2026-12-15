import sys

from app.env import setup_cuda_dlls

setup_cuda_dlls()  # must happen before faster-whisper / ctranslate2 loads

from app.ui import run_app  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_app())
