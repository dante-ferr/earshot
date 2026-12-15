"""How often the real Whisper hears the trigger in many synthetic voices and audio conditions."""

import ctypes
from collections import defaultdict

import numpy as np

from earshot.audio.sources import RATE
from earshot.speech.transcriber import Transcriber
from earshot.trigger.phrase import TriggerPhrase

VOICES = ["pt-br", "pt-br+m1", "pt-br+m3", "pt-br+m7", "pt-br+f1", "pt-br+f3", "pt-br+f5",
          "pt-br+croak", "pt-br+klatt", "pt-br+whisper", "pt", "pt+f4"]
WITH_NAME = ["Dante.", "Dante?", "Dante, como funciona o boot?", "Como funciona o boot, Dante?",
             "Então, Dante, quais políticas existem?", "Dante, me explica o escalonador.",
             "Uma pergunta para o Dante.", "Dante, por quê?"]
WITHOUT_NAME = ["Diante disso, seguimos.", "Antes de começar, um aviso.",
                "Durante a aula ele explicou.", "Daniel, como funciona o boot?",
                "Danilo, me explica o escalonador.", "É um problema gigante.",
                "O servidor está distante.", "Eles dançam bastante."]
SPEEDS = {"slow": 120, "normal": 165, "fast": 230}


class Speaker:
    """espeak-ng through ctypes, from the espeakng-loader package."""

    def __init__(self):
        import espeakng_loader

        self.lib = ctypes.CDLL(espeakng_loader.get_library_path())
        self.rate = self.lib.espeak_Initialize(
            1, 0, str(espeakng_loader.get_data_path()).encode(), 0)
        self.pcm = bytearray()
        callback = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int,
                                    ctypes.c_void_p)

        def collect(samples, count, _events):
            if samples and count > 0:
                self.pcm.extend(ctypes.string_at(samples, count * 2))
            return 0

        self.callback = callback(collect)
        self.lib.espeak_SetSynthCallback(self.callback)

    def say(self, text, voice, words_per_minute):
        """Return the speech as float32 at the rate Whisper expects."""
        self.pcm.clear()
        if self.lib.espeak_SetVoiceByName(voice.encode()) != 0:
            raise ValueError(f"unknown voice: {voice}")
        self.lib.espeak_SetParameter(1, words_per_minute, 0)
        data = text.encode() + b"\0"
        self.lib.espeak_Synth(data, len(data), 0, 1, 0, 1, None, None)
        self.lib.espeak_Synchronize()
        audio = np.frombuffer(bytes(self.pcm), np.int16).astype(np.float32) / 32768
        times = np.arange(0, len(audio), self.rate / RATE)
        audio = np.interp(times, np.arange(len(audio)), audio).astype(np.float32)
        return np.pad(audio, RATE // 4)


def band_pass(audio, low, high):
    spectrum = np.fft.rfft(audio)
    frequencies = np.fft.rfftfreq(len(audio), 1 / RATE)
    spectrum[(frequencies < low) | (frequencies > high)] = 0
    return np.fft.irfft(spectrum, len(audio)).astype(np.float32)


def add_noise(audio, ratio_db):
    noise = np.random.default_rng(0).standard_normal(len(audio))
    level = np.sqrt(np.mean(audio**2)) / 10 ** (ratio_db / 20)
    return (audio + noise * level).astype(np.float32)


def add_echo(audio):
    result = audio.copy()
    for delay, gain in ((0.08, 0.5), (0.17, 0.3)):
        shift = int(delay * RATE)
        result[shift:] += gain * audio[:-shift]
    return result


CONDITIONS = {
    "clean": lambda a: a,
    "quiet": lambda a: a * 0.05,
    "phone": lambda a: band_pass(a, 300, 3400),
    "noise": lambda a: add_noise(a, 10),
    "echo": add_echo,
}


def run_voices(whisper_model):
    speaker = Speaker()
    trigger = TriggerPhrase("Dante")
    transcriber = Transcriber(whisper_model, "pt", trigger.hint())
    scores = defaultdict(lambda: [0, 0])  # (axis, value) -> [correct, total]
    misses, false_triggers = [], []

    def check(sentence, expected, voice, speed, condition):
        audio = CONDITIONS[condition](speaker.say(sentence, voice, SPEEDS[speed]))
        heard = transcriber.transcribe(audio)
        found = trigger.found_in(heard)
        kind = "name heard" if expected else "no false trigger"
        for key in (("all", ""), ("voice", voice), ("speed", speed), ("condition", condition),
                    ("sentence", sentence)):
            scores[(kind, *key)][0] += found == expected
            scores[(kind, *key)][1] += 1
        if found != expected:
            where = f"{voice}, {speed}, {condition}"
            (misses if expected else false_triggers).append((sentence, heard, where))

    for voice in VOICES:
        for condition in CONDITIONS:
            for sentence in WITH_NAME:
                check(sentence, True, voice, "normal", condition)
            for sentence in WITHOUT_NAME:
                check(sentence, False, voice, "normal", condition)
        for speed in ("slow", "fast"):
            for sentence in WITH_NAME:
                check(sentence, True, voice, speed, "clean")
            for sentence in WITHOUT_NAME:
                check(sentence, False, voice, speed, "clean")

    for (kind, axis, value), (ok, total) in sorted(scores.items()):
        print(f"{kind:18}{axis:11}{value:42}{ok:4}/{total} {100 * ok / total:5.1f}%")
    for title, found in (("MISSED", misses), ("FALSE TRIGGER", false_triggers)):
        heard_as = defaultdict(int)
        for _, heard, _ in found:
            heard_as[heard] += 1
        print(f"\n{title}: {len(found)}. Most frequent transcripts:")
        for heard, count in sorted(heard_as.items(), key=lambda item: -item[1])[:30]:
            print(f"  {count:3}x {heard}")
