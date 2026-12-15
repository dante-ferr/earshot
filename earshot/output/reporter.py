"""What the user sees: the terminal and notifications, or JSON lines for the GUI.

Each heard line has a number, so the user can pick it to have Claude respond to it. Each call to
Claude has a request number, which ties its answer to what was sent.
"""

import json
import shutil
import subprocess
import sys
import threading
import time


class TerminalReporter:
    def __init__(self, links=None, stream=None):
        self.stream = stream or sys.stdout
        self.links = links  # LinkServer, to make each line a link that asks Claude about it
        self.notifies = shutil.which("notify-send") is not None
        self._lock = threading.Lock()
        self._live = False

    def _print(self, text):
        with self._lock:
            if self._live:
                self.stream.write("\n")
                self._live = False
            print(text, file=self.stream, flush=True)

    def loading(self, whisper):
        self._print(f"Loading the {whisper} speech model…")

    def listening(self, trigger, can_respond):
        self._print(f"Listening. Say '{trigger}' followed by the question. Ctrl+C to quit.")
        if can_respond:
            how = "Click a line or type its number" if self.links else "Type a line's number"
            self._print(f"{how} and press Enter to have Claude respond to it.")

    def hearing(self, text, speaking):
        """The speech in progress, rewritten on one line. Empty and quiet clears it."""
        if not self.stream.isatty():
            return
        with self._lock:
            if not text and not speaking:
                if self._live:
                    self.stream.write("\n")
                    self.stream.flush()
                    self._live = False
                return
            shown = text or "…"
            if len(shown) > 120:
                shown = "…" + shown[-119:]
            label = "hearing" if speaking else "waiting"
            self.stream.write(f"\r\033[K\033[2m… {label}: {shown}\033[0m")
            self.stream.flush()
            self._live = True

    def heard(self, line, text):
        if self.links:
            # OSC 8 hyperlink: terminals that support it open the URL on click.
            text = f"\033]8;;{self.links.url(line)}\033\\{text}\033]8;;\033\\"
        self._print(f"\033[2m{line:>3}\033[0m · {text}" if self.stream.isatty()
                    else f"{line:>3} · {text}")

    def sending(self, request, passage, respond=False):
        verb = "asking now" if respond else "sending"
        self._print(f"» {verb}: {' '.join(passage.new)}")

    def responding(self, request, line, text):
        self._print(f"» asking Claude about line {line}: {text}")

    def no_question(self, request, passage):
        self._print(f"(no question yet in: {' '.join(passage.new)})")

    def answer(self, request, passage, reply):
        heard = " ".join(passage.new)
        self._print(f"\n━━ {heard}\n{reply}\n━━\n")
        if self.notifies:
            subprocess.run(["notify-send", "--app-name=earshot", "--expire-time=60000",
                            "--", heard, reply], check=False)

    def failed(self, request, passage, message):
        self.answer(request, passage, f"({message})")

    def error(self, message):
        self._print(f"({message})")


class JsonReporter:
    """One JSON object per line, each with an "event" key. Read by the GUI."""

    def __init__(self, stream):
        self.stream = stream
        self._lock = threading.Lock()

    def _emit(self, event, **fields):
        line = json.dumps({"event": event, "time": time.time(), **fields}, ensure_ascii=False)
        with self._lock:
            self.stream.write(line + "\n")
            self.stream.flush()

    def loading(self, whisper):
        self._emit("loading", whisper=whisper)

    def listening(self, trigger, can_respond):
        self._emit("listening", trigger=trigger, can_respond=can_respond)

    def hearing(self, text, speaking):
        self._emit("hearing", text=text, speaking=speaking)

    def heard(self, line, text):
        self._emit("heard", line=line, text=text)

    def sending(self, request, passage, respond=False):
        self._emit("sending", request=request, text=" ".join(passage.new), respond=respond)

    def responding(self, request, line, text):
        self._emit("responding", request=request, line=line, text=text)

    def no_question(self, request, passage):
        self._emit("no_question", request=request)

    def answer(self, request, passage, reply):
        self._emit("answer", request=request, text=" ".join(passage.new), reply=reply)

    def failed(self, request, passage, message):
        self._emit("failed", request=request, message=message)

    def error(self, message):
        self._emit("error", message=message)
