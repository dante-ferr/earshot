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


def check_model(text):
    """Return the model's name or alias, or raise ValueError."""
    name = text.strip()
    if len(name.split()) != 1 or name.startswith("-"):
        raise ValueError("the model is one word, such as opus")
    return name


@dataclass(frozen=True)
class Setting:
    check: Callable[[str], str]  # returns the value to use, or raises ValueError
    question: str


SETTINGS = {
    "repo": Setting(check_repo, "Repository to answer about (path)"),
    "trigger": Setting(check_trigger,
                       "Trigger (word or phrase that marks a question, such as your name)"),
    "model": Setting(check_model, "Model of the agent (such as haiku or sonnet)"),
}


class SettingsStore:
    """One file per setting."""

    def __init__(self, directory=None):
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.directory = Path(directory) if directory else config / "earshot"

    def _path(self, key, agent=None):
        """Where a setting is stored. Each agent keeps its own model; Claude uses `model`."""
        if key == "model" and agent and agent != "claude":
            return self.directory / f"model-{agent}"
        return self.directory / key

    def save(self, key, value, agent=None):
        """Check the value, then save and return it."""
        value = SETTINGS[key].check(value)
        path = self._path(key, agent)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value + "\n")
        print(f"Saved {key} '{value}' in {path}")
        return value

    def ask(self, key, options=(), agent=None):
        """Ask until the answer is valid, save it and return it.

        With options, as (value, description), they are listed and can be picked by number.
        """
        question = SETTINGS[key].question
        if options:
            current = self.saved(key, agent)
            width = max(len(value) for value, _ in options)
            for number, (value, description) in enumerate(options, 1):
                mark = " (saved)" if value == current else ""
                print(f"{number:>3}. {value:<{width}}  {description}{mark}".rstrip())
            question = f"{key.capitalize()} (number or name)"
        while True:
            try:
                answer = input(f"{question}: ").strip()
                if options and answer.isdigit():
                    if not 1 <= int(answer) <= len(options):
                        raise ValueError(f"pick a number from 1 to {len(options)}")
                    answer = options[int(answer) - 1][0]
                return self.save(key, answer, agent)
            except ValueError as error:
                print(error)

    def saved(self, key, agent=None):
        """Return what an earlier run saved, or None if there is nothing valid."""
        path = self._path(key, agent)
        if path.is_file():
            try:
                return SETTINGS[key].check(path.read_text())
            except ValueError as error:
                print(f"warning: saved {key}: {error}", file=sys.stderr)
        return None

    def get(self, key):
        """Return what an earlier run saved, asking if there is nothing valid."""
        return self.saved(key) or self.ask(key)
