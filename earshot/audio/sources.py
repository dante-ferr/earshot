"""Where the audio comes from. A source yields mono float32 chunks at RATE."""

import subprocess
from abc import ABC, abstractmethod

import numpy as np

RATE = 16000
CHUNK = RATE // 2  # samples read at a time (0.5 s)


class AudioSource(ABC):
    @abstractmethod
    def chunks(self):
        """Yield the audio, CHUNK samples at a time."""


class SystemAudio(AudioSource):
    """What is playing on the sound output, captured with parec."""

    def __init__(self, device="@DEFAULT_MONITOR@"):
        self.device = device

    def chunks(self):
        command = ["parec", f"--device={self.device}", "--format=s16le", f"--rate={RATE}",
                   "--channels=1", "--latency-msec=100"]
        with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
            try:
                while data := process.stdout.read(CHUNK * 2):
                    samples = np.frombuffer(data[: len(data) // 2 * 2], np.int16)
                    yield samples.astype(np.float32) / 32768
            finally:
                process.terminate()
        raise SystemExit("Audio capture (parec) stopped.")


class FileAudio(AudioSource):
    """An audio file, for testing."""

    def __init__(self, path):
        self.path = path

    def chunks(self):
        from faster_whisper.audio import decode_audio

        audio = decode_audio(self.path, sampling_rate=RATE)
        audio = np.concatenate([audio, np.zeros(3 * RATE, np.float32)])
        for start in range(0, len(audio), CHUNK):
            yield audio[start : start + CHUNK]
