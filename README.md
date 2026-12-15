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
punctuation between words are ignored in the trigger,
and, in Portuguese, so are spellings that sound alike ("Danchi" for "Dante").

Requirements: Linux with PipeWire or PulseAudio (`parec`), `uv`, Claude Code (`claude`) and,
preferably, an NVIDIA GPU. If `claude` is not logged in, earshot starts the login when it opens.

## How it works

1. `parec` captures the sound output (not the microphone).
2. Voice activity detection splits it into utterances; 1.5 s of silence ends one (`--pause`).
3. `faster-whisper` transcribes locally with `large-v3`, which hears names far better than the
   lighter `large-v3-turbo` (`make WHISPER=large-v3-turbo`, for less GPU memory or CPU use). The spoken language defaults to Portuguese (`--language`).
4. From the utterance with the trigger on, the speech is gathered into a passage, which is sent once
   it goes quiet: after 2.5 s if it ends in a question mark, after 5 s otherwise, after 8 s if only
   the trigger was said. Speech that starts within 25 s of it still counts, up to 60 s after the
   trigger, so a late question is not lost.
5. `claude -p` receives the passage, the 20 utterances before it, the repository's `README.md` and
   `docs/**/*.md`, and decides whether something is being asked: the question may come before or
   after the trigger, with explanations in between. If nothing is asked, earshot stays silent. It
   can only read files in that repository.

`make test` runs the tests of the trigger logic. `make eval` stress tests it with odd conversations,
judged by Claude Haiku, and with synthetic voices under several audio conditions.

All options: `uv run python -m earshot --help`, passed through with `make ARGS="..."`.

## Code layout

```
earshot/
  cli.py          options and saved settings; builds the app
  app.py          Earshot: connects the parts below
  settings.py     SettingsStore
  audio/          AudioSource (SystemAudio, FileAudio) and Segmenter
  speech/         Transcriber (faster-whisper)
  trigger/        TriggerPhrase and PassageGatherer
  assistant/      Claude, Repository and the instructions
  output/         Reporter: terminal and notifications
tests/            trigger logic, no audio or Claude
evals/            stress tests with the real Claude and Whisper
```

## Privacy

Audio never leaves your machine and nothing is recorded. Each time the trigger is heard, the
transcript around it, the previous utterances and the documents are sent to Anthropic. Tell the people in the
conversation.
