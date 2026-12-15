"""Asking an agent about a repository."""

from earshot.assistant.claude import Claude

# The values of --agent. To add one, subclass base.Agent and list it here.
AGENTS = {"claude": Claude}
