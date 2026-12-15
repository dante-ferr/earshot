"""Split a stream of chunks into utterances, with voice activity detection."""

import threading
from dataclasses import dataclass

import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps

from earshot.audio.sources import CHUNK, RATE

MAX_UTTERANCE = 30 * RATE


@dataclass
class Utterance:
    audio: np.ndarray
    start: float  # seconds since the audio began
    end: float


@dataclass
class Tick:
    """The state after a chunk."""

    now: float
    speaking: bool
    utterance: Utterance | None = None  # set when one has just ended
    partial: np.ndarray | None = None  # the speech so far, while it is still going on
    cut: bool = False  # this tick honored a request to end the speech now


class Segmenter:
    def __init__(self, pause):
        self.pause = pause  # seconds of silence that end an utterance
        self.options = VadOptions(min_silence_duration_ms=300, speech_pad_ms=200)
        self._cut = threading.Event()

    def cut(self):
        """End the current utterance on the next chunk, without waiting for silence."""
        self._cut.set()

    def segment(self, chunks):
        """Yield a Tick after each chunk."""
        buffer = np.zeros(0, np.float32)
        total = 0
        for chunk in chunks:
            buffer = np.concatenate([buffer, chunk])
            total += len(chunk)
            now = total / RATE
            speech = get_speech_timestamps(buffer, self.options)
            forced = self._cut.is_set()
            if forced:
                self._cut.clear()
            if not speech:
                buffer = buffer[-CHUNK:]
                yield Tick(now, False, cut=forced)
                continue
            silence = len(buffer) - speech[-1]["end"]
            ended = forced or silence >= self.pause * RATE or len(buffer) >= MAX_UTTERANCE
            if not ended:
                partial = buffer[speech[0]["start"]:speech[-1]["end"]].copy()
                yield Tick(now, True, partial=partial)
                continue
            start = total - len(buffer) + speech[0]["start"]
            yield Tick(now, False, Utterance(buffer, start / RATE, (total - silence) / RATE),
                       cut=forced)
            buffer = np.zeros(0, np.float32)
