# earshot

Listens to what is playing on your system. When someone says your trigger (a name or any other
word or phrase) followed by a question, Claude answers it based on the repository you point it to. The answer is printed in
the terminal and shown as a notification.

```
make setup                        # once: libraries and Whisper model
make                              # listen and answer
make REPO=~/other/project         # about another repository, this run only
make repo                         # change the saved repository
make trigger                      # change the saved trigger
make transcribe                   # only transcribe, without calling Claude
```

`make help` lists the targets and variables.

The first run asks for the repository and the trigger (there are no defaults) and saves them in
`~/.config/earshot/` (under `$XDG_CONFIG_HOME` if set). `make repo` and `make trigger` ask for a new
value; `make repo REPO=~/other/project` and `make trigger TRIGGER="ok computer"` set it directly.
`make ARGS='--trigger "ok computer"'` uses another trigger for a single run. Case, accents and
punctuation between words are ignored in the trigger.

Requirements: Linux with PipeWire or PulseAudio (`parec`), `uv`, Claude Code (`claude`) and,
preferably, an NVIDIA GPU. If `claude` is not logged in, earshot starts the login when it opens.

## How it works

1. `parec` captures the sound output (not the microphone).
2. Voice activity detection splits it into utterances; 1.5 s of silence ends one (`--pause`).
3. `faster-whisper` transcribes locally. The spoken language defaults to Portuguese (`--language`).
4. If an utterance has the trigger, the question is what follows it. If the trigger is said alone,
   the next utterance counts, as long as it starts within 8 s.
5. `claude -p` receives the question, the 4 previous utterances, the repository's `README.md` and
   `docs/**/*.md`. It can only read files in that repository.

Script options: `uv run earshot.py --help`, passed through with `make ARGS="..."`.

## Privacy

Audio never leaves your machine and nothing is recorded. For each detected question, its
transcript, the previous utterances and the documents are sent to Anthropic. Tell the people in the
conversation.
