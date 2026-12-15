"""The application: audio goes in, utterances are gathered into passages, answers come out."""

import itertools
import threading

from earshot.assistant.base import AgentError
from earshot.assistant.repository import Repository
from earshot.audio.segmenter import Segmenter
from earshot.audio.sources import FileAudio, SystemAudio
from earshot.speech.transcriber import Transcriber
from earshot.trigger.gatherer import HISTORY, Passage, PassageGatherer
from earshot.trigger.phrase import TriggerPhrase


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
            if tick.utterance:
                self._take(tick.utterance)
            self._send(self.gatherer.poll(tick.now, tick.speaking))
        self._send(self.gatherer.flush())
        for call in self._calls:
            call.join()

    def _take(self, utterance):
        if text := self.transcriber.transcribe(utterance.audio):
            # The spelling hint is the trigger repeated. Whisper sometimes writes that
            # back when nobody said it ("Dante, dante"). Leave a single mention alone.
            if self.gatherer.trigger.hint_echo(text):
                return
            with self._lock:
                line = len(self._lines)
                self._lines.append(text)
            self.reporter.heard(line, text)
            self.gatherer.feed(text, utterance.start, utterance.end)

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

    def _send(self, passage):
        if not passage:
            return
        request = next(self._requests)
        self.reporter.sending(request, passage)
        if self.answering:
            self._call(request, passage)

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
