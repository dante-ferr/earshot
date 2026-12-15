"""What every agent shares: the prompt it is given and how its reply is read."""

import shlex
import subprocess
from abc import ABC, abstractmethod

from earshot.assistant.prompt import NO_QUESTION, RESPOND_PROMPT, SYSTEM_PROMPT

TIMEOUT = 180  # seconds


class AgentError(Exception):
    pass


class Agent(ABC):
    """An agent run from the command line.

    What is overheard is untrusted and ends up in the prompt, so `command` must only let the agent
    read files inside the repository: no writing, running programs, network or MCP servers.
    """

    name: str  # for messages
    program: str  # executable that must be installed
    default_model: str
    login_command: str  # what the user types to log in

    def __init__(self, model=None):
        self.model = model or self.default_model

    def offered(self):
        """Models to show before, or without, asking the program. (name, description)."""
        return [(self.default_model, "")]

    def models(self):
        """The models to choose from, as (name, description). Empty if the agent cannot tell."""
        return self.offered()

    @abstractmethod
    def logged_in(self):
        """Whether it is logged in, without asking anything."""

    def login_notice(self):
        """What to say before the login command runs."""
        return f"{self.name} is not logged in. Starting the login."

    def ensure_login(self):
        """Open the login if there is none. Return whether it is logged in afterwards."""
        if self.logged_in():
            return True
        print(self.login_notice(), flush=True)
        subprocess.run(shlex.split(self.login_command), check=False)
        return self.logged_in()

    @abstractmethod
    def command(self, system_prompt):
        """The command that reads the prompt on stdin and prints only the reply."""

    def ask(self, passage, trigger, repository, respond=False):
        """Return the answer, or None if the passage holds no question.

        With respond, the user picked the passage themselves: there is always an answer.
        """
        parts = [repository.documents()]
        if not respond:
            parts.append(f"Trigger: {trigger}")
        for name in ("before", "already_sent", "new"):
            if lines := getattr(passage, name):
                parts.append(f"<{name}>\n" + "\n".join(lines) + f"\n</{name}>")
        try:
            result = subprocess.run(self.command(RESPOND_PROMPT if respond else SYSTEM_PROMPT), input="\n\n".join(parts),
                                    cwd=repository.path, capture_output=True, text=True,
                                    timeout=TIMEOUT, check=False)
        except subprocess.TimeoutExpired:
            raise AgentError(f"{self.name} did not answer within {TIMEOUT} s") from None
        if result.returncode != 0:
            raise AgentError(f"{self.program} error: {(result.stderr or result.stdout).strip()}")
        reply = result.stdout.strip()
        if respond:
            return reply.removeprefix(NO_QUESTION).strip() or f"({self.name} had nothing to add.)"
        return None if reply.startswith(NO_QUESTION) else reply
