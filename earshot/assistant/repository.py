"""The repository that answers are based on."""

import sys
from pathlib import Path

MAX_CONTEXT_BYTES = 300_000


class Repository:
    def __init__(self, path):
        self.path = Path(path)

    def documents(self):
        """Concatenate the README and the docs."""
        parts, size = [], 0
        for path in [self.path / "README.md", *sorted((self.path / "docs").rglob("*.md"))]:
            if not path.is_file():
                continue
            name = path.relative_to(self.path)
            content = path.read_text(errors="replace")
            part = f"<document path='{name}'>\n{content}\n</document>"
            size += len(part.encode())
            if size > MAX_CONTEXT_BYTES:
                print(f"warning: context cut before {name}", file=sys.stderr)
                break
            parts.append(part)
        return "\n".join(parts)
