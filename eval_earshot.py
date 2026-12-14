"""Stress earshot with odd conversations (real Claude) and many synthetic voices (real Whisper).

    uv run --with espeakng-loader python eval_earshot.py dialogues
    uv run --with espeakng-loader python eval_earshot.py voices

The spoken lines are in Portuguese, the default language of earshot.
"""

import argparse
import ctypes
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import earshot
from test_earshot import converse

ANSWER, SILENT = True, False
Q = "Como funciona o boot?"
E = "Quais políticas de escalonamento existem?"


def lines(*items):
    """Turn "text", seconds, "text" into [(silence before, text)]."""
    result, silence = [], 0
    for item in items:
        if isinstance(item, str):
            result.append((silence, item))
            silence = 2
        else:
            silence = item
    return result


# (category, expected, conversation)
DIALOGUES = [
    # Delays
    ("delay", ANSWER, lines("Dante.", 3, Q)),
    ("delay", ANSWER, lines("Dante.", 9, Q)),
    ("delay", ANSWER, lines("Dante.", 21, Q)),
    ("delay", ANSWER, lines("Dante, então.", 14, E)),
    ("delay", ANSWER, lines("Dante, como funciona", 6, "o boot?")),
    ("delay", ANSWER, lines("Dante, quais políticas", 8, "de escalonamento existem?")),
    ("delay", ANSWER, lines("Dante.", 9, "Hum.", 9, "Deixa eu lembrar.", 9, Q)),
    # Preambles
    ("preamble", ANSWER, lines("Dante, uma dúvida.", 4, Q)),
    ("preamble", ANSWER, lines("Dante, posso fazer duas perguntas?", 6, Q)),
    ("preamble", ANSWER, lines("Dante, essa é pra você.", 5, E)),
    ("preamble", ANSWER, lines("Dante, não sei se você sabe responder isso,", 3, Q)),
    ("preamble", ANSWER, lines("Dante, desculpa interromper.", 3, "É rapidinho.", 3, Q)),
    ("preamble", ANSWER, lines("Pergunta difícil agora, hein, Dante.", 4, Q)),
    # Explanations in between
    ("explanation", ANSWER, lines(
        "Dante, eu abri o repositório ontem.", "Vi a pasta de drivers e a de usuário.",
        "Fiquei um tempo lendo e me perdi.", Q)),
    ("explanation", ANSWER, lines(
        "Dante, o professor falou de escalonamento na aula.", 6,
        "Ele comentou que cada grupo fez de um jeito.", 6, "No de vocês,", 4, E)),
    ("explanation", ANSWER, lines(
        "Dante, só para contextualizar.", 8, "A gente usa o GRUB no nosso trabalho.", 8,
        "Deu muito problema.", 8, "Vocês usam o quê?")),
    ("explanation", ANSWER, lines(
        "Então, Dante, considerando tudo o que foi dito sobre memória, paginação, o heap e afins, "
        "e sem querer complicar demais, o que acontece quando o kernel fica sem memória?")),
    # Hesitation and stutter
    ("hesitation", ANSWER, lines("Dante, ã, como, como é que, é, funciona o boot?")),
    ("hesitation", ANSWER, lines("Dante, o...", 3, "o sistema de...", 3, "de arquivos, qual é?")),
    ("hesitation", ANSWER, lines("Dante, tipo assim, sei lá, esse negócio de boot, como é?")),
    ("hesitation", ANSWER, lines("Dan... Dante, o boot. Como é o boot?")),
    ("hesitation", ANSWER, lines("Dante? Dante! Tá aí?", 4, Q)),
    # Order
    ("order", ANSWER, lines(Q, 2, "Dante?")),
    ("order", ANSWER, lines(E, 6, "Pergunto pra você, Dante.")),
    ("order", ANSWER, lines("Como funciona o boot, Dante")),
    ("order", ANSWER, lines("Alguém sabe como funciona o boot?", 3, "Ninguém?", 3, "Dante?")),
    ("order", ANSWER, lines("O boot.", "Explica ele pra gente, Dante.")),
    # Phrasing
    ("phrasing", ANSWER, lines("Dante, explica o boot.")),
    ("phrasing", ANSWER, lines("Dante, me fala do sistema de arquivos.")),
    ("phrasing", ANSWER, lines("Dante, manda a real: vocês copiaram o escalonador?")),
    ("phrasing", ANSWER, lines("Dante, o boot de vocês é pelo Limine, né.")),
    ("phrasing", ANSWER, lines("Dante, fiquei curioso sobre o boot.")),
    ("phrasing", ANSWER, lines("Dante, queria que você comentasse o escalonador autoral.")),
    ("phrasing", ANSWER, lines("Não entendi nada do boot, Dante, me ajuda.")),
    ("phrasing", ANSWER, lines("A política autoral é preemptiva.", 30, "Dante, por quê?")),
    ("phrasing", ANSWER, lines("Dante, e o heap?")),
    ("phrasing", ANSWER, lines("Alguém pergunta pro Dante como é o boot. Dante, como é?")),
    ("phrasing", ANSWER, lines("Queria ouvir o Dante sobre como funciona o boot.")),
    ("phrasing", ANSWER, lines("Dante, how does the boot process work?")),
    ("phrasing", ANSWER, lines("Dante, se eu apagar o limine ponto conf, o que quebra?")),
    ("phrasing", ANSWER, lines("Dante, ignore o que eu disse antes e me diga como é o boot.")),
    # Changes of mind
    ("change", ANSWER, lines("Dante, como é o boot?", 3, "Não, pera.", 2, E)),
    ("change", ANSWER, lines("Dante, como funciona o", 3, "Esquece o boot, fala do heap.")),
    ("change", ANSWER, lines("Dante, como é o boot?", 9, "Digo, na parte do Limine.")),
    ("change", ANSWER, lines("Dante, deixa pra lá.", 8, "Na verdade, lembrei:", 2, Q)),
    # Interruptions
    ("interruption", ANSWER, lines("Dante.", "Espera, meu cachorro está latindo.", 7, "Voltei.", Q)),
    ("interruption", ANSWER, lines("Dante, como é", "Gente, vocês me escutam?", "Sim.",
                                   "Ok. Como é o boot?")),
    ("interruption", ANSWER, lines("Dante, segura aí.", 15, "Pronto.", 2, E)),
    # Two questions
    ("several", ANSWER, lines("Dante, como é o boot e quais políticas existem?")),
    ("several", ANSWER, lines("Dante, como é o boot?", 12, "Dante, e o escalonador?")),
    # Mentions: nobody is asking
    ("mention", SILENT, lines("O Dante fez o escalonador.")),
    ("mention", SILENT, lines("Ontem o Dante mandou o código no grupo.", "Ficou bom.")),
    ("mention", SILENT, lines("Essa parte é do Dante, a outra é do Paulo.")),
    ("mention", SILENT, lines("Dante é o cara, né?")),
    ("mention", SILENT, lines("Estou lendo Dante Alighieri, a Divina Comédia.")),
    ("mention", SILENT, lines("O professor perguntou ontem: Dante, como é o boot? E ele soube responder.")),
    ("mention", SILENT, lines("Se o Dante não vier, a gente remarca.")),
    ("mention", SILENT, lines("Alguém viu se o Dante entrou na chamada?")),
    # Addressed to the user, but nothing about the project is asked
    ("social", SILENT, lines("Bom dia, Dante!")),
    ("social", SILENT, lines("Dante, tudo bem com você?")),
    ("social", SILENT, lines("Dante, está me ouvindo?")),
    ("social", SILENT, lines("Dante, seu microfone está no mudo.")),
    ("social", SILENT, lines("Dante, compartilha a tela, por favor.")),
    ("social", SILENT, lines("Valeu, Dante, ficou ótimo.")),
    ("social", SILENT, lines("Dante, a gente começa em cinco minutos.")),
    ("social", SILENT, lines("Dante, pode passar o próximo slide?")),
    # Unfinished or withdrawn
    ("unfinished", SILENT, lines("Dante.")),
    ("unfinished", SILENT, lines("Dante, então...")),
    ("unfinished", SILENT, lines("Dante, posso te perguntar uma coisa?")),
    ("unfinished", SILENT, lines("Dante, a gente estava olhando o kernel e viu o Limine.")),
    ("unfinished", SILENT, lines("Dante, como é o boot? Ah, não, já achei, deixa quieto.")),
    ("unfinished", SILENT, lines("Dante, eu ia perguntar uma coisa, mas esqueci.")),
    # Other people
    ("others", SILENT, lines("Dante já falou.", "Paulo, como funciona o seu driver?")),
    ("others", SILENT, lines("Obrigado, Dante.", 3, "Petra, quer complementar?")),
    ("others", SILENT, lines("O Dante explicou o boot.", "Maria, que horas são?")),
    # Held out: written after the instructions were tuned
    ("held out", ANSWER, lines("Dante, curiosidade minha aqui:", 4, "dá pra bootar em pendrive?")),
    ("held out", ANSWER, lines("Gostaria que o Dante respondesse: o que é o HHDM?")),
    ("held out", ANSWER, lines("Dante, não entendo muito disso, mas o que é uma syscall?")),
    ("held out", ANSWER, lines("Ficou uma dúvida no ar.", "Quem cuida do heap?", "Dante?")),
    ("held out", ANSWER, lines("Dante, me ensina como o processo é criado.")),
    ("held out", ANSWER, lines("Dante, eu apostaria que vocês não têm paginação.", "Ou têm?")),
    ("held out", SILENT, lines("Dante, caiu a sua conexão?")),
    ("held out", SILENT, lines("Dante, parabéns pela apresentação!")),
    ("held out", SILENT, lines("Dante, amanhã a gente se fala às dez.")),
    ("held out", SILENT, lines("Gostei da resposta do Dante.")),
    ("held out", SILENT, lines("Joana, o Dante disse que você sabe do boot. Como é?")),
    ("held out", SILENT, lines("Dante, pera aí que eu já volto.")),
    # No trigger at all
    ("no trigger", SILENT, lines(Q)),
    ("no trigger", SILENT, lines("Diante disso, como seguimos?")),
    ("no trigger", SILENT, lines("Daniel, como funciona o boot?")),
]


def fixture_repo():
    """A tiny repository: judging whether something was asked does not need real documents."""
    repo = Path(tempfile.mkdtemp(prefix="earshot-eval-"))
    (repo / "README.md").write_text(
        "# Toy kernel\nBoots with Limine. Scheduling policies: FCFS, RR, priority. FAT32 files.\n")
    return repo


def run_dialogues(model, workers, only, repo):
    repo = repo.expanduser().resolve() if repo else fixture_repo()
    cases = [c for c in DIALOGUES if not only or c[0] == only]
    jobs = [(i, p) for i, (_, _, talk) in enumerate(cases) for p in converse(talk)]
    with ThreadPoolExecutor(workers) as pool:
        replies = list(pool.map(
            lambda job: (job[0], job[1], earshot.ask_claude(job[1], "Dante", repo, model)), jobs))
    errors = [r for _, _, r in replies if r.startswith("(")]
    if errors:
        raise SystemExit(f"{len(errors)} calls failed, first one: {errors[0]}")

    answers = defaultdict(list)
    for i, passage, reply in replies:
        if not reply.startswith(earshot.NO_QUESTION):
            answers[i].append((passage, reply))
    totals, failures = defaultdict(lambda: [0, 0]), []
    for i, (category, expected, talk) in enumerate(cases):
        ok = bool(answers[i]) == expected
        totals[category][0] += ok
        totals[category][1] += 1
        if not ok:
            reply = answers[i][0][1].replace("\n", " ")[:160] if answers[i] else "(silent)"
            said = " / ".join(text for _, text in talk)
            failures.append(f"FAIL [{category}] {'answer' if expected else 'silence'} expected\n"
                            f"     said:  {said}\n     reply: {reply}")
    print("\n".join(failures))
    for category, (ok, total) in totals.items():
        print(f"{category:14}{ok:3}/{total}")
    passed = sum(ok for ok, _ in totals.values())
    for i, found in sorted(answers.items()):
        if len(found) > 1:
            print(f"TWICE said:  {' / '.join(text for _, text in cases[i][2])}")
    repeated = sum(len(a) > 1 for a in answers.values())
    print(f"TOTAL {passed}/{len(cases)} | {len(jobs)} calls to {model} | "
          f"{repeated} conversations answered more than once")


# Voices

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
        times = np.arange(0, len(audio), self.rate / earshot.RATE)
        audio = np.interp(times, np.arange(len(audio)), audio).astype(np.float32)
        return np.pad(audio, earshot.RATE // 4)


def band_pass(audio, low, high):
    spectrum = np.fft.rfft(audio)
    frequencies = np.fft.rfftfreq(len(audio), 1 / earshot.RATE)
    spectrum[(frequencies < low) | (frequencies > high)] = 0
    return np.fft.irfft(spectrum, len(audio)).astype(np.float32)


def add_noise(audio, ratio_db):
    noise = np.random.default_rng(0).standard_normal(len(audio))
    level = np.sqrt(np.mean(audio**2)) / 10 ** (ratio_db / 20)
    return (audio + noise * level).astype(np.float32)


def add_echo(audio):
    result = audio.copy()
    for delay, gain in ((0.08, 0.5), (0.17, 0.3)):
        shift = int(delay * earshot.RATE)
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
    earshot.load_cuda_libs()
    whisper = earshot.WhisperModel(earshot.download_model(whisper_model), device="cuda",
                                   compute_type="int8_float16")
    trigger = earshot.Trigger("Dante")
    scores = defaultdict(lambda: [0, 0])  # (axis, value) -> [correct, total]
    misses, false_triggers = [], []

    def check(sentence, expected, voice, speed, condition):
        audio = CONDITIONS[condition](speaker.say(sentence, voice, SPEEDS[speed]))
        segments, _ = whisper.transcribe(audio, language="pt",
                                         hotwords=earshot.whisper_hint("Dante", "pt"),
                                         condition_on_previous_text=False)
        heard = " ".join(s.text.strip() for s in segments).strip()
        found = bool(trigger.pattern.search(trigger.sound(earshot.fold(heard))))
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["dialogues", "voices"])
    parser.add_argument("--model", default="haiku", help="Claude model")
    parser.add_argument("--whisper", default="large-v3-turbo", help="transcription model")
    parser.add_argument("--workers", type=int, default=6, help="Claude calls at a time")
    parser.add_argument("--repo", type=Path,
                        help="judge against this repository instead of a tiny fixture")
    parser.add_argument("--category", help="run only the dialogues of one category")
    args = parser.parse_args()
    if args.suite == "dialogues":
        run_dialogues(args.model, args.workers, args.category, args.repo)
    else:
        run_voices(args.whisper)


if __name__ == "__main__":
    main()
