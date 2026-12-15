import sys
import tempfile
import unittest

from earshot.assistant.base import Agent, AgentError
from earshot.assistant.repository import Repository
from earshot.trigger.gatherer import Passage


class Fake(Agent):
    """Runs a Python one-liner in place of a real agent."""

    name = program = "fake"
    default_model = "small"
    login_command = "fake login"

    def __init__(self, script, model=None):
        super().__init__(model)
        self.script = script

    def logged_in(self):
        return True

    def ensure_login(self):
        return True

    def command(self, system_prompt):
        return [sys.executable, "-c", self.script]


class AgentTest(unittest.TestCase):
    def ask(self, script, respond=False):
        with tempfile.TemporaryDirectory() as path:
            passage = Passage(before=[], already_sent=[], new=["Dante, how does it boot?"])
            return Fake(script).ask(passage, "Dante", Repository(path), respond)

    def test_the_prompt_goes_in_and_the_reply_comes_out(self):
        reply = self.ask("import sys; print(sys.stdin.read())")
        self.assertIn("Trigger: Dante", reply)
        self.assertIn("<new>\nDante, how does it boot?\n</new>", reply)
        self.assertNotIn("<before>", reply)

    def test_no_question_is_none(self):
        self.assertIsNone(self.ask("print('NO_QUESTION')"))

    def test_responding_to_a_picked_line_always_replies(self):
        reply = self.ask("import sys; print(sys.stdin.read())", respond=True)
        self.assertNotIn("Trigger:", reply)
        self.assertIsNotNone(self.ask("print('NO_QUESTION')", respond=True))

    def test_a_failed_run_raises(self):
        with self.assertRaisesRegex(AgentError, "broken"):
            self.ask("raise SystemExit('broken')")

    def test_model_defaults_to_the_agents(self):
        self.assertEqual(Fake("").model, "small")
        self.assertEqual(Fake("", "large").model, "large")
