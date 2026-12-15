"""What the window needs from a login line: the address, if the line has one."""

import re

_URL = re.compile(r"https://[^\s<>\"']+")


def login_url(text):
    """The first https address in a login line, or None."""
    match = _URL.search(text or "")
    if not match:
        return None
    return match.group(0).rstrip(".,)")
