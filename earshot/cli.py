"""Command line: read the options and saved settings, then assemble and run the app."""

import argparse
import shutil

from earshot.assistant.claude import Claude
from earshot.settings import SETTINGS, SettingsStore


def build_parser():
    parser = argparse.ArgumentParser(prog="earshot", description=__doc__)
    parser.add_argument("repo", nargs="?", help="repository the answers are based on, for this "
                        "run only (default: the saved one, asked on the first run)")
    parser.add_argument("--trigger", help="word or phrase that triggers an answer, for this run "
                        "only (default: the saved one, asked on the first run)")
    parser.add_argument("--set-repo", nargs="?", const="", metavar="PATH",
                        help="save another repository and exit (asks if PATH is omitted)")
    parser.add_argument("--set-trigger", nargs="?", const="", metavar="TEXT",
                        help="save another trigger and exit (asks if TEXT is omitted)")
    parser.add_argument("--language", default="pt", help="spoken language")
    parser.add_argument("--whisper", default="large-v3",
                        help="transcription model (large-v3-turbo is lighter)")
    parser.add_argument("--model", default="sonnet", help="Claude model")
    parser.add_argument("--device", default="@DEFAULT_MONITOR@", help="parec audio source")
    parser.add_argument("--file", help="read an audio file instead of the system audio")
    parser.add_argument("--pause", type=float, default=1.5,
                        help="seconds of silence that end an utterance")
    parser.add_argument("--no-answer", action="store_true", help="only transcribe and detect")
    return parser


def change_settings(store, changes):
    for key, value in changes.items():
        if value:
            store.save(key, value)
        else:
            store.ask(key)


def main():
    parser = build_parser()
    args = parser.parse_args()
    store = SettingsStore()

    changes = {"repo": args.set_repo, "trigger": args.set_trigger}
    changes = {key: value for key, value in changes.items() if value is not None}
    if changes:
        try:
            change_settings(store, changes)
        except ValueError as error:
            parser.error(str(error))
        except EOFError:
            parser.error("no input to ask for the value: pass it in the command")
        return

    for tool in ("parec", "claude"):
        if not shutil.which(tool):
            parser.error(f"program not found: {tool}")
    try:
        repo = store.get("repo") if args.repo is None else SETTINGS["repo"].check(args.repo)
        phrase = (store.get("trigger") if args.trigger is None
                  else SETTINGS["trigger"].check(args.trigger))
    except ValueError as error:
        parser.error(str(error))
    except EOFError:
        parser.error("nothing saved and no input to ask: pass the repository and --trigger")

    claude = Claude(args.model)
    # Now, rather than failing on the first question.
    if not args.no_answer and not claude.ensure_login():
        parser.error("Claude is not logged in: run 'claude auth login'")

    # Imported here: loading Whisper's libraries is slow and the commands above do not need them.
    from earshot.app import Earshot

    Earshot.from_options(args, repo, phrase, claude).run()
