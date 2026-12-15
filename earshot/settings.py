"""What is saved between runs, in ~/.config/earshot/."""

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from earshot.trigger.phrase import trigger_words


def check_trigger(text):
    """Return the trigger to use, or raise ValueError."""
    if not trigger_words(text):
        raise ValueError("the trigger needs at least one word")
    return text.strip()


def check_repo(text):
    """Return the repository's absolute path, or raise ValueError."""
    path = Path(text.strip()).expanduser().resolve()
    if not text.strip() or not path.is_dir():
        raise ValueError(f"repository not found: {text.strip()}")
    return str(path)


@dataclass(frozen=True)
class Setting:
    check: Callable[[str], str]  # returns the value to use, or raises ValueError
    question: str


SETTINGS = {
    "repo": Setting(check_repo, "Repository to answer about (path)"),
    "trigger": Setting(check_trigger,
                       "Trigger (word or phrase that marks a question, such as your name)"),
}


class SettingsStore:
    """One file per setting."""

    def __init__(self, directory=None):
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.directory = Path(directory) if directory else config / "earshot"

    def save(self, key, value):
        """Check the value, then save and return it."""
        value = SETTINGS[key].check(value)
        path = self.directory / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value + "\n")
        print(f"Saved {key} '{value}' in {path}")
        return value

    def ask(self, key):
        """Ask until the answer is valid, save it and return it."""
        while True:
            try:
                return self.save(key, input(f"{SETTINGS[key].question}: "))
            except ValueError as error:
                print(error)

    def get(self, key):
        """Return what an earlier run saved, asking if there is nothing valid."""
        path = self.directory / key
        if path.is_file():
            try:
                return SETTINGS[key].check(path.read_text())
            except ValueError as error:
                print(f"warning: saved {key}: {error}", file=sys.stderr)
        return self.ask(key)
