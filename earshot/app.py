"""The application: audio goes in, utterances are gathered into passages, answers come out."""

import itertools
import sys
import threading

from earshot.assistant.base import AgentError
from earshot.assistant.repository import Repository
from earshot.audio.segmenter import Segmenter
from earshot.audio.sources import RATE, FileAudio, SystemAudio
from earshot.speech.transcriber import Transcriber
from earshot.trigger.gatherer import HISTORY, Passage, PassageGatherer
from earshot.trigger.phrase import TriggerPhrase

# New samples of the current utterance before another live transcription.
PREVIEW_EVERY = RATE


class Earshot:
    def __init__(self, source, segmenter, transcriber, gatherer, agent, repository, reporter,
                 answering=True):
        self.source = source
        self.segmenter = segmenter
        self.transcriber = transcriber
        self.gatherer = gatherer
        self.agent = agent
        self.repository = repository
        self.reporter = reporter
        self.answering = answering
        self._calls = []
        self._lines = []  # everything heard; a line's number is its index
        self._lock = threading.Lock()
        self._requests = itertools.count(1)
        self._state = threading.Lock()
        self._speaking = False
        self._pending_text = ""
        self._preview_text = ""
        self._preview_samples = 0
        self._preview_generation = 0
        self._preview_busy = False
        self._preview_pending = None
        self._preview_thread = None
        self._hearing_shown = None

    @classmethod
    def from_options(cls, options, repo, phrase, agent, reporter):
        trigger = TriggerPhrase(phrase, options.language)
        source = FileAudio(options.file) if options.file else SystemAudio(options.device)
        return cls(
            source=source,
            segmenter=Segmenter(options.pause),
            transcriber=Transcriber(options.whisper, options.language, trigger.hint()),
            gatherer=PassageGatherer(trigger),
            agent=agent,
            repository=Repository(repo),
            reporter=reporter,
            answering=not options.no_answer,
        )

    def run(self):
        """Listen until the audio ends, then wait for the pending answers."""
        self.reporter.listening(self.gatherer.trigger.text, self.answering)
        for tick in self.segmenter.segment(self.source.chunks()):
            self._on_tick(tick)
        self._send(self.gatherer.flush())
        for call in self._calls:
            call.join()

    def _on_tick(self, tick):
        if tick.utterance:
            self._take(tick.utterance, keep=tick.cut)
            self._drop_preview()
        if tick.cut:
            # The user asked now: answer this speech instead of waiting for the pause.
            self._send(self.gatherer.flush(), respond=True)
        else:
            self._send(self.gatherer.poll(tick.now, tick.speaking))
        self._follow(tick)

    def ask_now(self):
        """Send the speech in progress without waiting for the pause. Safe from any thread."""
        if not self.answering:
            self.reporter.error("answers are off (--no-answer)")
            return
        self.segmenter.cut()

    def _take(self, utterance, keep=False):
        if text := self.transcriber.transcribe(utterance.audio):
            # The spelling hint is the trigger repeated. Whisper sometimes writes that
            # back when nobody said it ("Dante, dante"). Leave a single mention alone.
            if self.gatherer.trigger.hint_echo(text):
                return
            with self._lock:
                line = len(self._lines)
                self._lines.append(text)
            self.reporter.heard(line, text)
            self.gatherer.feed(text, utterance.start, utterance.end, keep=keep)

    def respond_to(self, line):
        """Have the agent respond to a heard line, picked by the user. Safe from any thread."""
        if not self.answering:
            self.reporter.error("answers are off (--no-answer)")
            return
        with self._lock:
            if not 0 <= line < len(self._lines):
                self.reporter.error(f"there is no line {line}")
                return
            passage = Passage(self._lines[max(0, line - HISTORY) : line], [], [self._lines[line]])
        request = next(self._requests)
        self.reporter.responding(request, line, self._lines[line])
        self._call(request, passage, respond=True)

    def _send(self, passage, respond=False):
        if not passage:
            return
        request = next(self._requests)
        self.reporter.sending(request, passage, respond)
        if self.answering:
            self._call(request, passage, respond)

    def _drop_preview(self):
        with self._state:
            self._preview_generation += 1
            self._preview_text = ""
            self._preview_pending = None
            self._preview_samples = 0

    def _follow(self, tick):
        """Show that speech is coming in, and transcribe it while it is still going on."""
        pending = self.gatherer.pending()
        partial = tick.partial if tick.speaking else None
        launch = None
        with self._state:
            self._speaking = tick.speaking
            self._pending_text = pending
            if partial is None:
                self._preview_samples = 0
            elif len(partial) >= PREVIEW_EVERY and len(partial) - self._preview_samples >= PREVIEW_EVERY:
                self._preview_samples = len(partial)
                if self._preview_busy:
                    self._preview_pending = partial
                else:
                    self._preview_busy = True
                    launch = (partial, self._preview_generation)
        if launch:
            self._preview_thread = threading.Thread(target=self._preview, args=launch, daemon=True)
            self._preview_thread.start()
        self._emit_hearing()

    def _preview(self, audio, generation):
        try:
            text = self.transcriber.transcribe(audio, preview=True)
        except Exception as error:
            print(f"warning: live transcription failed ({error})", file=sys.stderr)
            text = ""
        with self._state:
            if generation == self._preview_generation and text:
                self._preview_text = text
            again = self._preview_pending
            self._preview_pending = None
            generation = self._preview_generation
            if again is None:
                self._preview_busy = False
        if again is not None:
            self._preview(again, generation)
        else:
            self._emit_hearing()

    def _emit_hearing(self):
        with self._state:
            speaking = self._speaking
            pending = self._pending_text
            partial = self._preview_text if speaking else ""
        if speaking and partial:
            text = f"{pending} {partial}".strip() if pending else partial
        elif speaking or pending:
            text = pending
        else:
            text = ""
        state = (speaking, text)
        with self._state:
            if state == self._hearing_shown:
                return
            if self._hearing_shown is None and not speaking and not text:
                self._hearing_shown = state
                return
            self._hearing_shown = state
        self.reporter.hearing(text, speaking)

    def _call(self, request, passage, respond=False):
        # One thread per call, so a slow answer does not hold back the next one.
        call = threading.Thread(target=self._answer, args=(request, passage, respond), daemon=True)
        call.start()
        self._calls.append(call)

    def _answer(self, request, passage, respond):
        try:
            reply = self.agent.ask(passage, self.gatherer.trigger.text, self.repository, respond)
        except AgentError as error:
            self.reporter.failed(request, passage, str(error))
            return
        if reply is None:
            self.reporter.no_question(request, passage)
        else:
            self.reporter.answer(request, passage, reply)
