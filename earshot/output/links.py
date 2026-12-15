"""Clickable lines in the terminal.

Each heard line is printed as an OSC 8 hyperlink to earshot://respond/<pid>/<line>. Clicking it
makes the terminal open the URL, which the desktop hands to this module (registered with
`python -m earshot.output.links --install`); it passes the line number to the running earshot
through a Unix socket.
"""

import os
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlparse

SCHEME = "earshot"
DESKTOP_FILE = "earshot-link.desktop"


def socket_directory():
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/earshot-{os.getuid()}"
    return Path(runtime) / "earshot"


class LinkServer:
    """Listens for clicked lines and calls on_click with each line number."""

    def __init__(self, on_click):
        self.on_click = on_click
        self.pid = os.getpid()
        directory = socket_directory()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / f"{self.pid}.sock"
        self.path.unlink(missing_ok=True)
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._socket.bind(str(self.path))
        self._socket.listen()
        threading.Thread(target=self._serve, daemon=True).start()

    def url(self, line):
        return f"{SCHEME}://respond/{self.pid}/{line}"

    def close(self):
        self._socket.close()
        self.path.unlink(missing_ok=True)

    def _serve(self):
        while True:
            try:
                connection, _ = self._socket.accept()
            except OSError:
                return
            with connection:
                request = connection.recv(64).decode(errors="replace").split()
            if len(request) == 2 and request[0] == "respond" and request[1].isdigit():
                self.on_click(int(request[1]))


def is_registered():
    """Whether clicking an earshot:// link reaches this module."""
    if not shutil.which("xdg-mime"):
        return False
    result = subprocess.run(["xdg-mime", "query", "default", f"x-scheme-handler/{SCHEME}"],
                            capture_output=True, text=True, check=False)
    return result.stdout.strip() == DESKTOP_FILE


def install():
    """Register this module as the opener of earshot:// links, for the current user."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    path = data / "applications" / DESKTOP_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    # Quoted only when needed: xdg-open's generic fallback takes the quotes as part of the name.
    program, script = (f'"{p}"' if " " in str(p) else str(p)
                       for p in (sys.executable, Path(__file__).resolve()))
    path.write_text(f"""[Desktop Entry]
Type=Application
Name=earshot link
Comment=Has Claude respond to a line clicked in earshot
Exec={program} {script} %u
NoDisplay=true
Terminal=false
MimeType=x-scheme-handler/{SCHEME};
""")
    subprocess.run(["xdg-mime", "default", DESKTOP_FILE, f"x-scheme-handler/{SCHEME}"], check=True)
    print(f"Registered {path} for {SCHEME}:// links.")


def open_link(url):
    """Pass a clicked line to the earshot that printed it."""
    parts = urlparse(url)
    pid, line = (parts.path.strip("/").split("/") + ["", ""])[:2]
    if parts.scheme != SCHEME or parts.netloc != "respond" or not (pid.isdigit() and line.isdigit()):
        raise SystemExit(f"not an earshot link: {url}")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(str(socket_directory() / f"{pid}.sock"))
            connection.sendall(f"respond {line}\n".encode())
    except OSError:
        # Said here, and not with a failing exit: on failure xdg-open tries a web browser next.
        message = "That earshot is no longer running."
        print(message, file=sys.stderr)
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", "--app-name=earshot", "earshot", message], check=False)


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        install()
    elif len(sys.argv) == 2:
        open_link(sys.argv[1])
    else:
        raise SystemExit("usage: python -m earshot.output.links (--install | URL)")
