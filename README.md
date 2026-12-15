# earshot

Listens to what is playing on your system. When someone says your trigger (a name or any other
word or phrase) followed by a question, an agent answers it based on the repository you point it to.
Claude Code is the default. Grok, Gemini and Composer answer through the Cursor CLI, on your
Cursor subscription. The answer is printed in the terminal and shown as a notification.

```
make setup                        # once: libraries and Whisper model
make                              # listen and answer
make gui                          # the same, in a window
make REPO=~/other/project         # about another repository, this run only
make MODEL=opus                   # answer with another model, this run only
make AGENT=composer              # answer with Composer 2.5 (or grok, or gemini) on Cursor
make repo                         # change the saved repository
make trigger                      # change the saved trigger
make model                        # pick the saved model from a list (default: haiku)
make AGENT=grok model             # pick Grok's saved model (default: grok-4.7-high)
make transcribe                   # only transcribe, without calling an agent
```

`make help` lists the targets and variables.

## Asking about any line

Each line heard is numbered. Click one, or type its number and press Enter, and the agent responds
to it even if nobody said the trigger: it answers it if it asks something, or else explains, adds to or
corrects it from the repository. The 20 lines before it go along as context.

Clicking works in terminals with OSC 8 hyperlinks (kitty, foot, WezTerm, Ghostty, GNOME Terminal,
Konsole, Alacritty…; some need Ctrl+click). Each line links to `earshot://respond/<pid>/<line>`,
which the desktop opens with `python -m earshot.output.links`; it hands the line to the running
earshot over a socket in `$XDG_RUNTIME_DIR/earshot/`. `make setup` (or `make links`) registers that
handler. Without it, lines are not links and typing the number still works.

## The window

`make gui` opens a window that runs the same command line (`earshot --json`) and shows the
transcript beside the answers. While someone is speaking, that speech is written live at the
bottom of the transcript; click it to ask immediately, without waiting for the pause. Click a
finished line to ask about that line. Settings holds the repository, trigger
and model, which it saves through the CLI, so both share them, plus the agent, spoken language,
speech model and transcribe-only mode for the window. It uses the desktop's font (from qt6ct/qt5ct,
KDE or GTK settings) and follows its light or dark preference; `make gui ARGS="--font 'Inter 11'"`
or `ARGS=--theme=light` override them.

`earshot --json` prints one JSON event per line (`login` while the agent signs in, then `loading`,
`listening`, `hearing` while speech is in progress, `heard` with the line number, `sending` or
`responding` with a request number, then `answer`, `no_question` or `failed` for that request, and
`error`) and reads commands such as `{"respond": 12}` and `{"ask": true}` from its input. The window
opens the login page and keeps a button for it,
instead of printing the login command's log.

The first run asks for the repository and the trigger (there are no defaults) and saves them in
`~/.config/earshot/` (under `$XDG_CONFIG_HOME` if set). `make repo` and `make trigger` ask for a new
value; `make repo REPO=~/other/project` and `make trigger TRIGGER="ok computer"` set it directly.
The model is saved there too, separately for each agent. Until then Claude uses `haiku`, Grok uses
`grok-4.7-high`, Gemini uses `gemini-4-neon-high`, and Composer uses `composer-2.5`. `make model` lists the models that agent
offers, and `make AGENT=grok MODEL=grok-4.7-xhigh model` sets one directly.
`make ARGS='--trigger "ok computer"'` uses another trigger for a single run. Case, accents and
punctuation between words are ignored in the trigger,
and, in Portuguese, so are spellings that sound alike ("Danchi" for "Dante").

Requirements: Linux with PipeWire or PulseAudio (`parec`), `uv`, and preferably an NVIDIA GPU.
Claude needs Claude Code (`claude`). Grok, Gemini and Composer need the Cursor CLI (`cursor-agent`), logged in
to the Cursor subscription (`cursor-agent login`). If the chosen agent is not logged in, earshot
starts the login when listening starts, in the terminal and in the window.

## How it works

1. `parec` captures the sound output (not the microphone).
2. Voice activity detection splits it into utterances; 1.5 s of silence ends one (`--pause`).
3. `faster-whisper` transcribes locally with `large-v3`, which hears names far better than the
   lighter `large-v3-turbo` (`make WHISPER=large-v3-turbo`, for less GPU memory or CPU use). The spoken language defaults to Portuguese (`--language`).
4. From the utterance with the trigger on, the speech is gathered into a passage, which is sent once
   it goes quiet: after 2.5 s if it ends in a question mark, after 5 s otherwise, after 8 s if only
   the trigger was said. Speech that starts within 25 s of it still counts, up to 60 s after the
   trigger, so a late question is not lost. In the window, the words show up while they are still
   being said, and clicking that line sends the passage immediately.
5. The chosen agent receives the passage, the 20 utterances before it, the repository's `README.md`
   and `docs/**/*.md`, and decides whether something is being asked: the question may come before or
   after the trigger, with explanations in between. If nothing is asked, earshot stays silent. It
   can only read files in that repository. Grok, Gemini and Composer run as `cursor-agent -p --mode ask`, which
   is read-only, inside a sandbox.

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
  assistant/      Agent (Claude, Grok, Gemini, Composer), Repository and the instructions
  output/         Reporters (terminal and notifications, or JSON) and the clickable links
  gui/            the window (PySide6), a front end to `earshot --json`
tests/            trigger logic, agents and responding to lines, no audio or Claude
evals/            stress tests with the real Claude and Whisper
```

## Adding an agent

To add another, subclass `Agent` in `earshot/assistant/base.py`, as `claude.py` and `cursor_cli.py`
do, implement its abstract methods and list it in `AGENTS` in `earshot/assistant/__init__.py`. Then
run it with `make AGENT=name`.

The transcript is untrusted, so the agent's command must only allow reading files inside the
repository: no writing, running programs, network or MCP servers. `make eval` still runs Claude only.

## Privacy

Audio never leaves your machine and nothing is recorded. Each time the trigger is heard, the
transcript around it, the previous utterances and the documents are sent to the agent's provider:
Anthropic for Claude, and Cursor (which calls the model) for Grok, Gemini and Composer. Tell the people in the
conversation.
