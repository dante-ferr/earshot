import contextlib
import io
import json
import tempfile
import unittest
from unittest import mock

from earshot.assistant.claude import parse_models
from earshot.settings import SettingsStore


class ParseModelsTest(unittest.TestCase):
    def test_keeps_the_main_models(self):
        models = [
            {"value": "default", "displayName": "Default", "description": "d"},
            {"value": "opus", "displayName": "Opus", "description": "big"},
            {"value": "old", "displayName": "Old", "description": "d", "overflow": True},
        ]
        reply = {"type": "control_response", "response": {"response": {"models": models}}}
        output = "not json\n" + json.dumps({"type": "system"}) + "\n" + json.dumps(reply)
        self.assertEqual(parse_models(output), [("opus", "Opus: big")])

    def test_nothing_to_read(self):
        self.assertEqual(parse_models(""), [])


class PickTest(unittest.TestCase):
    def pick(self, *answers):
        options = [("sonnet", "quick"), ("opus", "big")]
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch("builtins.input", side_effect=answers):
                with contextlib.redirect_stdout(io.StringIO()):
                    return SettingsStore(directory).ask("model", options)

    def test_by_number(self):
        self.assertEqual(self.pick("2"), "opus")

    def test_by_name_even_if_not_listed(self):
        self.assertEqual(self.pick("claude-opus-4-8"), "claude-opus-4-8")

    def test_asks_again_after_a_wrong_number(self):
        self.assertEqual(self.pick("7", "", "1"), "sonnet")

    def test_each_agent_keeps_its_own_model(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(directory)
            store.save("model", "sonnet", "claude")
            store.save("model", "grok-4.7-high", "grok")
            self.assertEqual(store.saved("model", "claude"), "sonnet")
            self.assertEqual(store.saved("model", "grok"), "grok-4.7-high")
            self.assertIsNone(store.saved("model", "gemini"))
