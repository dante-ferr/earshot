"""Grok, Gemini and Composer on the Cursor subscription, through the Cursor agent CLI.

The transcript is untrusted. Ask mode is read-only, and the sandbox keeps shell commands inside
the workspace and off the network. MCP servers are not approved.
"""

import json
import os
import re
import subprocess
import sys

from earshot.assistant.base import Agent

# Cursor model ids, used when `cursor-agent models` cannot be asked.
GROK_MODELS = [
    ("grok-4.7-high", ""),
    ("grok-4.7-xhigh", ""),
    ("grok-4.7-medium", ""),
    ("grok-4.7-low", ""),
]
GEMINI_MODELS = [
    ("gemini-4-neon-high", ""),
    ("gemini-4-neon-xhigh", ""),
    ("gemini-4-neon-medium", ""),
    ("gemini-4-neon-low", ""),
]
COMPOSER_MODELS = [("composer-2.5", "")]

# The agent runs inside the repository it answers about, so this checkout has to be on its path.
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_LAUNCH = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from earshot.assistant.cursor_cli import invoke; "
    "raise SystemExit(invoke(sys.argv[2], sys.argv[3:]))"
)

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_MARK = re.compile(r"\s+\((?:current|default)(?:, (?:current|default))?\)$")


def parse_models(output):
    """Return (id, description) from `cursor-agent models`, or [] if there are none."""
    found = []
    for line in _ANSI.sub("", output).splitlines():
        model_id, separator, description = line.strip().partition(" - ")
        model_id = model_id.strip()
        if not separator or not model_id or any(character.isspace() for character in model_id):
            continue
        found.append((model_id, _MARK.sub("", description).strip()))
    return found


def reply_text(stdout):
    """The answer inside Cursor's JSON print output, or the text itself."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return stdout
    if isinstance(payload, dict) and isinstance(payload.get("result"), str):
        return payload["result"]
    return stdout


def invoke(instructions, command):
    """Run the Cursor CLI. Instructions have no flag of their own, so they lead the prompt."""
    prompt = instructions + "\n\n" + sys.stdin.read()
    result = subprocess.run(command, input=prompt, text=True, capture_output=True, check=False)
    sys.stderr.write(result.stderr or "")
    if result.returncode:
        if result.stdout:
            sys.stderr.write(result.stdout)
        return result.returncode
    sys.stdout.write(reply_text(result.stdout))
    return 0


class CursorAgent(Agent):
    """One model family on the Cursor subscription."""

    program = "cursor-agent"
    login_command = "cursor-agent login"
    family: str  # model ids start with this
    fallback: list

    def logged_in(self):
        result = subprocess.run([self.program, "status", "--format", "json"],
                                capture_output=True, text=True, check=False)
        try:
            return json.loads(result.stdout).get("isAuthenticated") is True
        except json.JSONDecodeError:
            return False

    def login_notice(self):
        return f"{self.name} answers through the Cursor subscription. Starting the login."

    def models(self):
        try:
            result = subprocess.run([self.program, "models"], capture_output=True, text=True,
                                    timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return self.fallback
        own = [item for item in parse_models(result.stdout) if item[0].startswith(self.family)]
        return own or self.fallback

    def command(self, system_prompt):
        return [
            sys.executable, "-c", _LAUNCH, _ROOT,
            system_prompt,
            self.program, "-p", "--mode", "ask", "--trust", "--sandbox", "enabled",
            "--output-format", "json", "--model", self.model,
        ]


class Grok(CursorAgent):
    name = "Grok"
    default_model = "grok-4.7-high"
    family = "grok"
    fallback = GROK_MODELS


class Gemini(CursorAgent):
    name = "Gemini"
    default_model = "gemini-4-neon-high"
    family = "gemini"
    fallback = GEMINI_MODELS


class Composer(CursorAgent):
    name = "Composer"
    default_model = "composer-2.5"
    family = "composer"
    fallback = COMPOSER_MODELS
