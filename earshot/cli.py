"""Command line: read the options and saved settings, then assemble and run the app."""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time

from earshot.assistant import AGENTS
from earshot.output.reporter import JsonReporter, TerminalReporter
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
    parser.add_argument("--set-model", nargs="?", const="", metavar="NAME",
                        help="save another model and exit (asks if NAME is omitted)")
    parser.add_argument("--language", default="pt", help="spoken language")
    parser.add_argument("--whisper", default="large-v3",
                        help="transcription model (large-v3-turbo is lighter)")
    parser.add_argument("--agent", choices=AGENTS, default="claude", help="agent that answers")
    parser.add_argument("--model", help="model of the agent, for this run only (default: the saved one, else " + ", ".join(
        f"{agent.default_model} for {key}" for key, agent in AGENTS.items()) + ")")
    parser.add_argument("--device", default="@DEFAULT_MONITOR@", help="parec audio source")
    parser.add_argument("--file", help="read an audio file instead of the system audio")
    parser.add_argument("--pause", type=float, default=1.5,
                        help="seconds of silence that end an utterance")
    parser.add_argument("--no-answer", action="store_true", help="only transcribe and detect")
    parser.add_argument("--json", action="store_true",
                        help="for programs such as the GUI: print events as JSON lines and read "
                        'commands such as {"respond": LINE} and {"ask": true} from the input; '
                        "never asks anything, and starts the login if the agent needs it")
    parser.add_argument("--show-settings", action="store_true",
                        help="print the saved settings as JSON and exit")
    return parser


_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def run_login(agent):
    """Start the login when needed, and report each line as a JSON event.

    The GUI reads these events. The login command's own output (the browser link included) is
    forwarded the same way. Return whether the agent is logged in afterwards.
    """
    if agent.logged_in():
        return True
    emit(agent.login_notice())
    # The window opens the page itself. Leaving this unset makes the CLI open a second one.
    environment = os.environ.copy()
    environment["NO_OPEN_BROWSER"] = "1"
    process = subprocess.Popen(shlex.split(agent.login_command), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               env=environment)
    try:
        for line in process.stdout:
            if text := _ANSI.sub("", line).strip():
                emit(text)
        process.wait()
    except KeyboardInterrupt:
        process.terminate()
        process.wait(timeout=5)
        raise
    finally:
        process.stdout.close()
    return agent.logged_in()


def emit(message):
    print(json.dumps({"event": "login", "time": time.time(), "message": message}), flush=True)


def change_settings(store, changes, agent_name):
    agent = AGENTS[agent_name]()
    for key, value in changes.items():
        if value:
            store.save(key, value, agent_name)
        else:
            store.ask(key, agent.models() if key == "model" else (), agent_name)


def read_commands(stream, app, as_json):
    """Read commands from the input.

    A line number has the agent respond to that line. JSON input also accepts {"respond": LINE}
    and {"ask": true}, which sends the speech in progress without waiting for the pause.
    """
    for raw in stream:
        if not raw.strip():
            continue
        try:
            if not as_json:
                app.respond_to(int(raw.strip()))
                continue
            command = json.loads(raw)
            if not isinstance(command, dict):
                raise ValueError
            if "respond" in command:
                app.respond_to(int(command["respond"]))
            elif command.get("ask") is True:
                app.ask_now()
            else:
                raise ValueError
        except (ValueError, TypeError, KeyError):
            app.reporter.error(f"not a command: {raw.strip()}")


def make_reporter(args, on_click):
    """Return the reporter and, in the terminal, the server of clickable lines (or None)."""
    if args.json:
        reporter = JsonReporter(sys.stdout)
        sys.stdout = sys.stderr  # keep the output for events only, whatever else prints
        return reporter, None
    links = None
    if sys.stdout.isatty() and not args.no_answer:
        from earshot.output import links as link_module

        if link_module.is_registered():
            links = link_module.LinkServer(on_click)
    return TerminalReporter(links), links


def main():
    parser = build_parser()
    args = parser.parse_args()
    store = SettingsStore()

    if args.show_settings:
        shown = {key: store.saved(key) for key in SETTINGS if key != "model"}
        shown["models"] = {name: store.saved("model", name) for name in AGENTS}
        shown["model"] = shown["models"][args.agent]
        print(json.dumps(shown))
        return

    changes = {"repo": args.set_repo, "trigger": args.set_trigger, "model": args.set_model}
    changes = {key: value for key, value in changes.items() if value is not None}
    if changes:
        try:
            change_settings(store, changes, args.agent)
        except ValueError as error:
            parser.error(str(error))
        except EOFError:
            parser.error("no input to ask for the value: pass it in the command")
        return

    try:
        model = (store.saved("model", args.agent) if args.model is None
                 else SETTINGS["model"].check(args.model))
    except ValueError as error:
        parser.error(str(error))
    agent = AGENTS[args.agent](model)
    for tool in ("parec", agent.program):
        if not shutil.which(tool):
            parser.error(f"program not found: {tool}")
    # The JSON input carries commands, so it cannot answer questions.
    get = store.saved if args.json else store.get
    try:
        repo = get("repo") if args.repo is None else SETTINGS["repo"].check(args.repo)
        phrase = get("trigger") if args.trigger is None else SETTINGS["trigger"].check(args.trigger)
    except ValueError as error:
        parser.error(str(error))
    except EOFError:
        repo = phrase = None
    if not (repo and phrase):
        parser.error("nothing saved and no input to ask: pass the repository and --trigger")

    # Now, rather than failing on the first question. JSON mode cannot ask on its input, but it
    # can still open the login, which the GUI shows.
    if not args.no_answer:
        signed_in = run_login(agent) if args.json else agent.ensure_login()
        if not signed_in:
            parser.error(f"{agent.name} is not logged in: run '{agent.login_command}'")

    app = None
    reporter, links = make_reporter(args, lambda line: app.respond_to(line))
    try:
        reporter.loading(args.whisper)
        # Imported here: loading Whisper's libraries is slow and the commands above do not need them.
        from earshot.app import Earshot

        app = Earshot.from_options(args, repo, phrase, agent, reporter)
        if args.json or sys.stdin.isatty():
            threading.Thread(target=read_commands, args=(sys.stdin, app, args.json),
                             daemon=True).start()
        app.run()
    finally:
        if links:
            links.close()
