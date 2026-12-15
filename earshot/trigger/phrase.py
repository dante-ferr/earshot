"""The trigger phrase and how it is recognized in a transcript."""

import re
import unicodedata

PUNCTUATION = ",.:;!?-–—"


def fold(text):
    """Lowercase without accents."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in text).lower()


def sound_alike(text):
    """Collapse the spellings Whisper gives to one sound in Brazilian Portuguese.

    "Dante" is pronounced, and often transcribed, as "Danti", "Dantchi" or "Danchi".
    """
    text = re.sub(r"t?ch(?=[ie])", "t", text)
    return re.sub(r"e(?=s?\b)", "i", text)


def confusable(word):
    """Pattern for a word and what Whisper writes when it mishears its consonants.

    "Dante" comes out as "Ganchi" or "Banchi". Short words are left exact: they are too common.
    """
    pattern = re.escape(word)
    if len(word) >= 5:
        if word[0] in "dgbt":
            pattern = "[dgbt]" + pattern[1:]
        pattern = re.sub(r"n[td]", "n[td]", pattern)
    return pattern


def trigger_words(text):
    """Split a trigger into its words, without the punctuation around them."""
    return [word for part in fold(text).split() if (word := part.strip(PUNCTUATION))]


class TriggerPhrase:
    def __init__(self, text, language="pt"):
        self.text = text
        self.language = language
        words = trigger_words(self._normalize(text))
        # The transcription may punctuate between the words ("ok, computer").
        to_pattern = confusable if language == "pt" else re.escape
        body = f"[\\s{re.escape(PUNCTUATION)}]+".join(map(to_pattern, words))
        plural = "s?" if words[-1][-1].isalnum() else ""
        self._pattern = re.compile(rf"(?<!\w){body}{plural}(?!\w)")

    def found_in(self, text):
        return bool(self._pattern.search(self._normalize(text)))

    def is_all_of(self, text):
        """Whether the text says nothing besides the trigger."""
        return not self._pattern.sub(" ", self._normalize(text)).strip(" " + PUNCTUATION)

    def hint_echo(self, text):
        """Whether Whisper wrote the spelling hint back, instead of something that was said.

        The hint repeats the trigger. One mention is someone calling it. The same words
        again, with nothing else, are the hint.
        """
        normalized = self._normalize(text)
        if len(self._pattern.findall(normalized)) < 2:
            return False
        return not self._pattern.sub(" ", normalized).strip(" " + PUNCTUATION)

    def hint(self):
        """Spelling hint for Whisper, which hears a name much more often when it sees it in use.

        It repeats the trigger so a line that is only that repetition can be told apart
        from someone saying the name once. See hint_echo.
        """
        return f"{self.text}, {self.text}? {self.text}."

    def _normalize(self, text):
        text = fold(text)
        return sound_alike(text) if self.language == "pt" else text
