# earshot

Listens to what is playing on your system. When someone says a name ("Dante" by default) followed
by a question, Claude answers it based on the repository you point it to. The answer is printed in
the terminal and shown as a notification.

```
make setup                        # once: libraries and Whisper model
make                              # listen and answer about ../zanux-sosim
make REPO=~/other/project         # about another repository
make transcribe                   # only transcribe, without calling Claude
```

`make help` lists the targets and variables.

Requirements: Linux with PipeWire or PulseAudio (`parec`), `uv`, an authenticated Claude Code
(`claude`) and, preferably, an NVIDIA GPU.

## How it works

1. `parec` captures the sound output (not the microphone).
2. Voice activity detection splits it into utterances; 1.5 s of silence ends one (`--pause`).
3. `faster-whisper` transcribes locally. The spoken language defaults to Portuguese (`--language`).
4. If an utterance has the name, the question is what follows it. If the name is said alone, the
   next utterance counts, as long as it starts within 8 s.
5. `claude -p` receives the question, the 4 previous utterances, the repository's `README.md` and
   `docs/**/*.md`. It can only read files in that repository.

Script options: `uv run earshot.py --help`, passed through with `make ARGS="..."`.

## Privacy

Audio never leaves your machine and nothing is recorded. For each detected question, its
transcript, the previous utterances and the documents are sent to Anthropic. Tell the people in the
conversation.
