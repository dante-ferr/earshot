import contextlib
import io
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from earshot.assistant.cursor_cli import (
    Composer, Gemini, Grok, in_family, invoke, merge_models, parse_models, reply_text,
)
from earshot.cli import run_login


class ParseModelsTest(unittest.TestCase):
    def test_reads_ids_and_drops_the_current_mark(self):
        output = "\x1b[36mgrok-4.7-high\x1b[0m \x1b[2m- Grok 4.7\x1b[0m \x1b[2m(current, default)\x1b[0m\n"
        output += "gemini-4-neon-high - Gemini 4 Neon\n"
        output += "Available models\n"
        output += "Tip: use --model <id> to switch.\n"
        self.assertEqual(parse_models(output), [
            ("grok-4.7-high", "Grok 4.7"),
            ("gemini-4-neon-high", "Gemini 4 Neon"),
        ])

    def test_keeps_only_the_family_when_asked(self):
        listed = [
            ("grok-4.7-high", "Grok"),
            ("cursor-grok-4.5-high", "Grok 4.5"),
            ("gemini-4-neon-high", "Gemini"),
            ("composer-2.5", "Composer 2.5"),
            ("composer-2.5-fast", "Composer 2.5 Fast"),
        ]
        self.assertEqual([item for item in listed if in_family(item[0], Grok.family)], [
            ("grok-4.7-high", "Grok"),
            ("cursor-grok-4.5-high", "Grok 4.5"),
        ])
        self.assertEqual([item for item in listed if in_family(item[0], Gemini.family)],
                         [("gemini-4-neon-high", "Gemini")])
        self.assertEqual([item for item in listed if in_family(item[0], Composer.family)], [
            ("composer-2.5", "Composer 2.5"),
            ("composer-2.5-fast", "Composer 2.5 Fast"),
        ])

    def test_fast_composer_stays_when_the_cli_omits_it(self):
        listed = merge_models([("composer-2.5", "Composer 2.5")], Composer.fallback)
        self.assertEqual([name for name, _ in listed], ["composer-2.5", "composer-2.5-fast"])

    def test_offered_composer_models_include_fast(self):
        names = [name for name, _ in Composer().offered()]
        self.assertGreater(len(names), 1)
        self.assertIn("composer-2.5-fast", names)
        self.assertIn("composer-2.5", names)


class ReplyTest(unittest.TestCase):
    def test_json_result(self):
        self.assertEqual(reply_text(json.dumps({"result": "NO_QUESTION"})), "NO_QUESTION")

    def test_plain_text_when_it_is_not_json(self):
        self.assertEqual(reply_text("just text"), "just text")


class InvokeTest(unittest.TestCase):
    def test_instructions_lead_the_prompt_and_the_reply_is_unwrapped(self):
        script = "import json,sys; print(json.dumps({'result': sys.stdin.read()}))"
        output = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("passage")):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                code = invoke("RULES", [sys.executable, "-c", script])
        self.assertEqual(code, 0)
        self.assertEqual(output.getvalue(), "RULES\n\npassage")

    def test_a_failed_run_returns_its_code(self):
        with mock.patch("sys.stdin", io.StringIO("passage")):
            with contextlib.redirect_stderr(io.StringIO()):
                code = invoke("RULES", [sys.executable, "-c", "raise SystemExit(3)"])
        self.assertEqual(code, 3)


class LoginTest(unittest.TestCase):
    def test_lines_from_the_login_become_events(self):
        script = "print('\\x1b[32mOpen https://example.test\\x1b[0m')"

        class Stub:
            name = "Stub"
            login_command = f"{sys.executable} -c {shlex.quote(script)}"

            def logged_in(self):
                return False

            def login_notice(self):
                return "Starting the login."

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertFalse(run_login(Stub()))
        events = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([event["event"] for event in events], ["login", "login"])
        self.assertEqual(events[0]["message"], "Starting the login.")
        self.assertEqual(events[1]["message"], "Open https://example.test")

    def test_a_session_that_is_already_signed_in_is_left_alone(self):
        class Signed:
            login_command = "false"

            def logged_in(self):
                return True

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertTrue(run_login(Signed()))
        self.assertEqual(output.getvalue(), "")


class CommandTest(unittest.TestCase):
    def test_ask_mode_names_the_model_and_does_not_approve_writes(self):
        command = Grok("grok-4.7-low").command("RULES")
        self.assertEqual(command[4], "RULES")
        agent = command[5:]
        self.assertEqual(agent[0], "cursor-agent")
        self.assertIn("--mode", agent)
        self.assertEqual(agent[agent.index("--mode") + 1], "ask")
        self.assertEqual(agent[agent.index("--model") + 1], "grok-4.7-low")
        self.assertNotIn("--force", agent)
        self.assertNotIn("--approve-mcps", agent)
        self.assertEqual(Gemini().model, "gemini-4-neon-high")
        self.assertEqual(Composer().model, "composer-2.5")

    def test_the_wrapper_runs_in_the_repository_it_answers_about(self):
        command = Composer().command("RULES")
        command[command.index("cursor-agent"):] = [
            sys.executable, "-c",
            "import json,sys; print(json.dumps({'result': sys.stdin.read()}))",
        ]
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(command, input="passage", text=True, capture_output=True,
                                    cwd=directory)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "RULES\n\npassage")
