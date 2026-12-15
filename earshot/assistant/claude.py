"""Claude Code, run headless and read-only."""

import json
import subprocess

from earshot.assistant.base import Agent

# Offered when Claude Code cannot be asked for its models.
ALIASES = [("sonnet", ""), ("opus", ""), ("haiku", "")]

# What the Agent SDK sends first; the reply lists the models, without calling any of them.
INITIALIZE = {"type": "control_request", "request_id": "models",
              "request": {"subtype": "initialize"}}


def parse_models(output):
    """Return the main models in Claude Code's reply to INITIALIZE, or [] if there are none."""
    for line in output.splitlines():
        try:
            message = json.loads(line)
            if message["type"] != "control_response":
                continue
            return [(model["value"], f"{model['displayName']}: {model['description']}")
                    for model in message["response"]["response"]["models"]
                    # "default" is whatever Claude Code would pick; "overflow" are older ones.
                    if model["value"] != "default" and not model.get("overflow")]
        except (ValueError, KeyError, TypeError):
            continue
    return []


class Claude(Agent):
    name = "Claude"
    program = "claude"
    default_model = "sonnet"
    login_command = "claude auth login"

    def logged_in(self):
        status = ["claude", "auth", "status"]
        return subprocess.run(status, capture_output=True, check=False).returncode == 0

    def ensure_login(self):
        if self.logged_in():
            return True
        print("Claude is not logged in. Starting the login.", flush=True)
        subprocess.run(["claude", "auth", "login"], check=False)
        return self.logged_in()

    def models(self):
        command = [
            "claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json",
            "--verbose", "--restricted", "--tools", "", "--strict-mcp-config",
            "--no-session-persistence",
        ]
        try:
            result = subprocess.run(command, input=json.dumps(INITIALIZE) + "\n",
                                    capture_output=True, text=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return ALIASES
        return parse_models(result.stdout) or ALIASES

    def command(self, system_prompt):
        return [
            "claude", "-p", "--model", self.model, "--system-prompt", system_prompt,
            # Read-only, inside the repository only.
            "--restricted", "--tools", "Read,Grep,Glob", "--strict-mcp-config",
            "--no-session-persistence",
        ]
