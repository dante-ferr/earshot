"""Local speech-to-text with faster-whisper."""

import ctypes
import sys
import threading
from pathlib import Path

from faster_whisper import WhisperModel
from faster_whisper.utils import download_model


def load_cuda_libs():
    """Load the CUDA libraries installed via pip, which ctranslate2 does not find by itself."""
    import nvidia.cublas
    import nvidia.cudnn

    for package in (nvidia.cublas, nvidia.cudnn):
        libs = sorted(Path(package.__path__[0], "lib").glob("*.so*"))
        # Some depend on others from the same package: retry until nothing else loads.
        while libs:
            failed = []
            for lib in libs:
                try:
                    ctypes.CDLL(str(lib), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    failed.append(lib)
            if len(failed) == len(libs):
                break
            libs = failed


class Transcriber:
    def __init__(self, model, language, hint):
        self.language = language
        self.hint = hint
        self._lock = threading.Lock()
        # Download before choosing the device, so a network failure does not look like no GPU.
        path = model if Path(model).is_dir() else download_model(model)
        try:
            load_cuda_libs()
            self.model = WhisperModel(path, device="cuda", compute_type="int8_float16")
        except (OSError, RuntimeError, ValueError, ImportError) as error:
            print(f"warning: no GPU ({error}); using the slower CPU", file=sys.stderr)
            self.model = WhisperModel(path, device="cpu", compute_type="int8")

    def transcribe(self, audio, preview=False):
        """Return the text, which may be empty.

        A preview is the speech still in progress: it decodes faster, and may be revised.
        """
        with self._lock:
            segments, _ = self.model.transcribe(
                audio, language=self.language, hotwords=self.hint,
                condition_on_previous_text=False, beam_size=1 if preview else 5,
                without_timestamps=preview)
        return " ".join(segment.text.strip() for segment in segments).strip()
