"""The GUI does nothing itself: it runs the earshot command line and reads its JSON events."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

PROJECT = Path(__file__).resolve().parents[2]


def command(*args):
    return [sys.executable, "-m", "earshot", *args]


def run(*args):
    """Run a quick command of the CLI. Return (succeeded, output, error message)."""
    result = subprocess.run(command(*args), cwd=PROJECT, capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=60, check=False)
    return result.returncode == 0, result.stdout, error_message(result.stderr)


def error_message(stderr):
    """The line of the CLI's error output that says what went wrong."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith("earshot: error:"):
            return line.removeprefix("earshot: error:").strip()
    return lines[-1] if lines else ""


def saved_settings():
    succeeded, output, error = run("--show-settings")
    if not succeeded:
        raise RuntimeError(error or "could not read the settings")
    return json.loads(output)


def save_setting(key, value, agent=None):
    """Save a setting through the CLI. Return an error message, or None.

    A model is saved for that agent, so Claude's model is not reused for Grok or Gemini.
    """
    args = [f"--set-{key}", value]
    if agent:
        args.extend(["--agent", agent])
    succeeded, _, error = run(*args)
    return None if succeeded else error or f"could not save the {key}"


class Listener(QObject):
    """A running `earshot --json`."""

    event = Signal(dict)
    stopped = Signal(int, str)  # exit code, and what went wrong if anything

    def __init__(self, parent=None):
        super().__init__(parent)
        self._process = None
        self._buffer = b""
        self._stderr = ""

    @property
    def running(self):
        return self._process is not None

    def start(self, args):
        if self._process:
            return
        self._buffer, self._stderr = b"", ""
        process = QProcess(self)
        process.setWorkingDirectory(str(PROJECT))
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONUNBUFFERED", "1")
        process.setProcessEnvironment(environment)
        process.readyReadStandardOutput.connect(self._read_output)
        process.readyReadStandardError.connect(self._read_errors)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._failed_to_start)
        self._process = process
        program, *arguments = command("--json", *args)
        process.start(program, arguments)

    def _command(self, payload):
        if self._process:
            self._process.write((json.dumps(payload) + "\n").encode())

    def respond(self, line):
        """Have the agent respond to a heard line."""
        self._command({"respond": line})

    def ask(self):
        """Send the speech in progress without waiting for the pause."""
        self._command({"ask": True})

    def stop(self):
        process = self._process
        if not process or process.state() == QProcess.ProcessState.NotRunning:
            return
        # Ctrl+C, so it stops the audio capture before leaving; killed if it hangs.
        os.kill(process.processId(), signal.SIGINT)
        QTimer.singleShot(5000, lambda: self._process is process and process.kill())

    def wait(self, milliseconds):
        if self._process:
            self._process.waitForFinished(milliseconds)

    def _read_output(self):
        self._buffer += bytes(self._process.readAllStandardOutput())
        *lines, self._buffer = self._buffer.split(b"\n")
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and "event" in event:
                self.event.emit(event)

    def _read_errors(self):
        text = bytes(self._process.readAllStandardError()).decode(errors="replace")
        self._stderr = (self._stderr + text)[-8000:]

    def _failed_to_start(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self._finished(-1, QProcess.ExitStatus.CrashExit)

    def _finished(self, code, status):
        if not self._process:
            return
        self._process.deleteLater()
        self._process = None
        interrupted = code in (0, -signal.SIGINT, 130) or status == QProcess.ExitStatus.CrashExit
        message = "" if code == 0 else error_message(self._stderr)
        self.stopped.emit(0 if interrupted and not message else code or 1, message)
