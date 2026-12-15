"""What the user sees: the terminal and desktop notifications."""

import shutil
import subprocess


class Reporter:
    def __init__(self):
        self.notifies = shutil.which("notify-send") is not None

    def listening(self, trigger):
        print(f"Listening. Say '{trigger}' followed by the question. Ctrl+C to quit.", flush=True)

    def heard(self, text):
        print(f"· {text}", flush=True)

    def sending(self, passage):
        print(f"» sending: {' '.join(passage.new)}", flush=True)

    def no_question(self, passage):
        print(f"(no question yet in: {' '.join(passage.new)})", flush=True)

    def answer(self, passage, reply):
        heard = " ".join(passage.new)
        print(f"\n━━ {heard}\n{reply}\n━━\n", flush=True)
        if self.notifies:
            subprocess.run(["notify-send", "--app-name=earshot", "--expire-time=60000",
                            "--", heard, reply], check=False)
