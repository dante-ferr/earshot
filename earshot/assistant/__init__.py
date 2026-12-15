"""Asking an agent about a repository."""

from earshot.assistant.claude import Claude
from earshot.assistant.cursor_cli import Composer, Gemini, Grok

# The values of --agent. To add one, subclass base.Agent and list it here.
AGENTS = {"claude": Claude, "grok": Grok, "gemini": Gemini, "composer": Composer}
