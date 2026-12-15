"""Live speech, and sending it immediately when the user asks now."""

import io
import json
import unittest

import numpy as np

from earshot.app import Earshot
from earshot.audio.segmenter import Tick, Utterance
from earshot.output.reporter import JsonReporter
from earshot.trigger.gatherer import PassageGatherer
from earshot.trigger.phrase import TriggerPhrase


class FakeAgent:
    def __init__(self):
        self.calls = []

    def ask(self, passage, trigger, repository, respond=False):
        self.calls.append((passage, respond))
        return "reply"


class FakeTranscriber:
    def __init__(self, text="Dante, como funciona o boot?"):
        self.text = text

    def transcribe(self, audio, preview=False):
        return "olá" if preview else self.text


class HearingTest(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.agent = FakeAgent()
        self.app = Earshot(
            None, None, FakeTranscriber(), PassageGatherer(TriggerPhrase("Dante")),
            self.agent, None, JsonReporter(self.output),
        )

    def events(self):
        return [json.loads(line) for line in self.output.getvalue().splitlines()]

    def test_speech_is_shown_while_it_is_still_going_on(self):
        partial = np.ones(16000, np.float32)
        self.app._on_tick(Tick(1.0, True, partial=partial))
        self.app._preview_thread.join(2)
        self.assertFalse(self.app._preview_thread.is_alive())
        heard = [event for event in self.events() if event["event"] == "hearing"]
        self.assertTrue(heard[-1]["speaking"])
        self.assertIn("olá", heard[-1]["text"])

    def test_a_finished_utterance_is_held_until_the_pause(self):
        utterance = Utterance(np.ones(100, np.float32), 0.0, 1.0)
        self.app._on_tick(Tick(1.0, False, utterance))
        hearing = [event for event in self.events() if event["event"] == "hearing"]
        self.assertEqual(hearing[-1]["text"], "Dante, como funciona o boot?")
        self.assertFalse(hearing[-1]["speaking"])
        self.assertEqual(self.agent.calls, [])

    def test_asking_now_sends_the_speech_without_a_trigger(self):
        self.app.transcriber = FakeTranscriber("como funciona o boot?")
        utterance = Utterance(np.ones(100, np.float32), 0.0, 1.0)
        self.app._on_tick(Tick(1.0, False, utterance, cut=True))
        for call in self.app._calls:
            call.join()
        passage, respond = self.agent.calls[0]
        self.assertTrue(respond)
        self.assertEqual(passage.new, ["como funciona o boot?"])
        sending = next(event for event in self.events() if event["event"] == "sending")
        self.assertTrue(sending["respond"])
        self.assertEqual(sending["text"], "como funciona o boot?")
