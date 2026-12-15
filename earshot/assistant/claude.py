"""Claude Code, run headless and read-only."""

import subprocess

from earshot.assistant.prompt import NO_QUESTION, SYSTEM_PROMPT

TIMEOUT = 180  # seconds


class ClaudeError(Exception):
    pass


class Claude:
    def __init__(self, model):
        self.model = model

    def ensure_login(self):
        """Open the login if there is none. Return whether it is logged in afterwards."""
        status = ["claude", "auth", "status"]
        if subprocess.run(status, capture_output=True, check=False).returncode == 0:
            return True
        print("Claude is not logged in. Starting the login.", flush=True)
        subprocess.run(["claude", "auth", "login"], check=False)
        return subprocess.run(status, capture_output=True, check=False).returncode == 0

    def ask(self, passage, trigger, repository):
        """Return the answer, or None if the passage holds no question."""
        parts = [repository.documents(), f"Trigger: {trigger}"]
        for name in ("before", "already_sent", "new"):
            if lines := getattr(passage, name):
                parts.append(f"<{name}>\n" + "\n".join(lines) + f"\n</{name}>")
        command = [
            "claude", "-p", "--model", self.model, "--system-prompt", SYSTEM_PROMPT,
            # Read-only, inside the repository only: what is overheard is untrusted.
            "--restricted", "--tools", "Read,Grep,Glob", "--strict-mcp-config",
            "--no-session-persistence",
        ]
        try:
            result = subprocess.run(command, input="\n\n".join(parts), cwd=repository.path,
                                    capture_output=True, text=True, timeout=TIMEOUT, check=False)
        except subprocess.TimeoutExpired:
            raise ClaudeError(f"Claude did not answer within {TIMEOUT} s") from None
        if result.returncode != 0:
            raise ClaudeError(f"claude error: {(result.stderr or result.stdout).strip()}")
        reply = result.stdout.strip()
        return None if reply.startswith(NO_QUESTION) else reply
