"""Decide which speech is sent to Claude, and when. What was asked is for Claude to decide."""

from collections import deque
from dataclasses import dataclass

# Seconds of silence, counted from the end of speech, before a passage is sent.
SETTLE_QUESTION = 2.5  # it ends with a question mark
SETTLE = 5.0  # it may still be going on
SETTLE_TRIGGER_ONLY = 8.0  # only the trigger was said so far
FOLLOW_UP_WINDOW = 25.0  # seconds in which later speech still counts after a passage is sent
FOLLOW_UP_LIMIT = 60.0  # but no longer than this after the trigger
MAX_PASSAGE = 60.0  # seconds after which a passage is sent even if nobody stops talking
HISTORY = 20  # utterances before a passage that are sent as context


@dataclass
class Passage:
    """A stretch of conversation around the trigger."""

    before: list  # utterances that came earlier
    already_sent: list  # utterances sent a moment ago, when this continues them
    new: list


class PassageGatherer:
    def __init__(self, trigger):
        self.trigger = trigger
        self._history = deque(maxlen=HISTORY)
        self._open = []  # utterances of the passage being gathered
        self._sent = []  # utterances already sent, which later speech may continue
        self._follow_until = self._follow_limit = float("-inf")
        # State of the open passage
        self._before = []
        self._started = self._ended = 0.0
        self._triggered = False

    def pending(self):
        """The speech gathered so far and not yet sent."""
        return " ".join(self._open)

    def feed(self, text, start, end, keep=False):
        """Take in an utterance.

        With keep, it joins the passage even when the trigger was not said, because the user
        asked to send this speech now.
        """
        triggered = self.trigger.found_in(text)
        if self._open or triggered or keep or start <= self._follow_until:
            if not self._open:
                self._before, self._started = list(self._history), start
                self._triggered = False
            self._open.append(text)
            self._triggered |= triggered
            self._ended = end
        self._history.append(text)

    def poll(self, now, speaking):
        """Return the passage if it is ready to be sent, or None."""
        if not self._open:
            return None
        overdue = now - self._started >= MAX_PASSAGE
        if not overdue and (speaking or now - self._ended < self._settle()):
            return None
        return self.flush()

    def flush(self):
        """Return whatever is gathered, or None."""
        if not self._open:
            return None
        already_sent = [] if self._triggered else self._sent
        before = [u for u in self._before if u not in already_sent]
        passage = Passage(before, already_sent, self._open)
        # Each passage extends the window, up to a limit that only the trigger moves.
        if self._triggered:
            self._follow_limit = self._ended + FOLLOW_UP_LIMIT
        self._follow_until = min(self._ended + FOLLOW_UP_WINDOW, self._follow_limit)
        self._sent = already_sent + self._open
        self._open = []
        return passage

    def _settle(self):
        text = " ".join(self._open)
        if self.trigger.is_all_of(text):
            return SETTLE_TRIGGER_ONLY
        return SETTLE_QUESTION if text.rstrip().endswith("?") else SETTLE
