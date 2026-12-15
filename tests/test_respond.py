"""Picking a line to have the agent respond to it: the app, the commands and the terminal links."""

import io
import json
import os
import tempfile
import threading
import unittest
from unittest import mock

from earshot.cli import read_commands
from earshot.output import links
from earshot.output.reporter import JsonReporter


class FakeAgent:
    def __init__(self):
        self.calls = []

    def ask(self, passage, trigger, repository, respond=False):
        self.calls.append((passage, respond))
        return "reply"


class FakeTrigger:
    text = "Dante"


class RespondTest(unittest.TestCase):
    def make_app(self, answering=True):
        from earshot.app import Earshot

        self.output = io.StringIO()
        self.agent = FakeAgent()
        gatherer = mock.Mock(trigger=FakeTrigger())
        app = Earshot(None, None, None, gatherer, self.agent, None, JsonReporter(self.output),
                      answering=answering)
        app._lines = [f"line {n}" for n in range(30)]
        return app

    def events(self):
        return [json.loads(line) for line in self.output.getvalue().splitlines()]

    def wait(self, app):
        for call in app._calls:
            call.join()

    def test_the_line_is_sent_with_what_came_before(self):
        app = self.make_app()
        app.respond_to(25)
        self.wait(app)
        passage, respond = self.agent.calls[0]
        self.assertTrue(respond)
        self.assertEqual(passage.new, ["line 25"])
        self.assertEqual(passage.before[-1], "line 24")
        kinds = [event["event"] for event in self.events()]
        self.assertEqual(kinds, ["responding", "answer"])
        self.assertEqual(self.events()[1]["request"], self.events()[0]["request"])

    def test_unknown_line_is_an_error(self):
        app = self.make_app()
        app.respond_to(99)
        self.assertEqual(self.events()[0]["event"], "error")
        self.assertEqual(self.agent.calls, [])

    def test_nothing_is_asked_when_answers_are_off(self):
        app = self.make_app(answering=False)
        app.respond_to(1)
        self.assertEqual(self.events()[0]["event"], "error")
        self.assertEqual(self.agent.calls, [])

    def test_commands(self):
        app = mock.Mock()
        read_commands(io.StringIO('{"respond": 3}\n{"ask": true}\nnonsense\n\n'), app, as_json=True)
        app.respond_to.assert_called_once_with(3)
        app.ask_now.assert_called_once_with()
        app.reporter.error.assert_called_once()
        app = mock.Mock()
        read_commands(io.StringIO("4\n"), app, as_json=False)
        app.respond_to.assert_called_once_with(4)


class LinkTest(unittest.TestCase):
    def test_a_clicked_link_reaches_the_server(self):
        with tempfile.TemporaryDirectory() as runtime, \
                mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": runtime}):
            clicked = threading.Event()
            lines = []
            server = links.LinkServer(lambda line: (lines.append(line), clicked.set()))
            try:
                url = server.url(7)
                self.assertEqual(url, f"earshot://respond/{os.getpid()}/7")
                links.open_link(url)
                self.assertTrue(clicked.wait(2))
                self.assertEqual(lines, [7])
            finally:
                server.close()
            self.assertFalse(server.path.exists())

    def test_other_links_are_refused(self):
        for url in ["https://example.com", "earshot://respond/abc/1", "earshot://other/1/2"]:
            with self.assertRaises(SystemExit):
                links.open_link(url)


if __name__ == "__main__":
    unittest.main()
