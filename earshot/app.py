"""The application: audio goes in, utterances are gathered into passages, answers come out."""

import threading

from earshot.assistant.claude import ClaudeError
from earshot.assistant.repository import Repository
from earshot.audio.segmenter import Segmenter
from earshot.audio.sources import FileAudio, SystemAudio
from earshot.output.reporter import Reporter
from earshot.speech.transcriber import Transcriber
from earshot.trigger.gatherer import PassageGatherer
from earshot.trigger.phrase import TriggerPhrase


class Earshot:
    def __init__(self, source, segmenter, transcriber, gatherer, claude, repository, reporter,
                 answering=True):
        self.source = source
        self.segmenter = segmenter
        self.transcriber = transcriber
        self.gatherer = gatherer
        self.claude = claude
        self.repository = repository
        self.reporter = reporter
        self.answering = answering
        self._calls = []

    @classmethod
    def from_options(cls, options, repo, phrase, claude):
        trigger = TriggerPhrase(phrase, options.language)
        source = FileAudio(options.file) if options.file else SystemAudio(options.device)
        return cls(
            source=source,
            segmenter=Segmenter(options.pause),
            transcriber=Transcriber(options.whisper, options.language, trigger.hint()),
            gatherer=PassageGatherer(trigger),
            claude=claude,
            repository=Repository(repo),
            reporter=Reporter(),
            answering=not options.no_answer,
        )

    def run(self):
        """Listen until the audio ends, then wait for the pending answers."""
        self.reporter.listening(self.gatherer.trigger.text)
        for tick in self.segmenter.segment(self.source.chunks()):
            if tick.utterance:
                self._take(tick.utterance)
            self._send(self.gatherer.poll(tick.now, tick.speaking))
        self._send(self.gatherer.flush())
        for call in self._calls:
            call.join()

    def _take(self, utterance):
        if text := self.transcriber.transcribe(utterance.audio):
            self.reporter.heard(text)
            self.gatherer.feed(text, utterance.start, utterance.end)

    def _send(self, passage):
        if not passage:
            return
        self.reporter.sending(passage)
        if not self.answering:
            return
        # One thread per passage, so a slow answer does not hold back the next one.
        call = threading.Thread(target=self._answer, args=(passage,), daemon=True)
        call.start()
        self._calls.append(call)

    def _answer(self, passage):
        try:
            reply = self.claude.ask(passage, self.gatherer.trigger.text, self.repository)
        except ClaudeError as error:
            reply = f"({error})"
        if reply is None:
            self.reporter.no_question(passage)
        else:
            self.reporter.answer(passage, reply)
