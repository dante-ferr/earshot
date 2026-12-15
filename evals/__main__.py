"""Stress earshot with odd conversations (real Claude) and synthetic voices (real Whisper).

    uv run --with espeakng-loader python -m evals dialogues
    uv run --with espeakng-loader python -m evals voices
"""

import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(prog="python -m evals", description=__doc__)
    parser.add_argument("suite", choices=["dialogues", "voices"])
    parser.add_argument("--model", default="haiku", help="Claude model")
    parser.add_argument("--whisper", default="large-v3", help="transcription model")
    parser.add_argument("--workers", type=int, default=6, help="Claude calls at a time")
    parser.add_argument("--repo", type=Path,
                        help="judge against this repository instead of a tiny fixture")
    parser.add_argument("--category", help="run only the dialogues of one category")
    args = parser.parse_args()
    # Each suite is imported only when it runs: the dialogues need no Whisper or espeak.
    if args.suite == "dialogues":
        from evals.judge import run_dialogues

        run_dialogues(args.model, args.workers, args.category, args.repo)
    else:
        from evals.voices import run_voices

        run_voices(args.whisper)


if __name__ == "__main__":
    main()
