"""Replay the conversations through the gatherer and let the real Claude judge each passage."""

import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from earshot.assistant.claude import Claude
from earshot.assistant.repository import Repository
from evals.cases import DIALOGUES
from tests.test_trigger import converse


def fixture_repo():
    """A tiny repository: judging whether something was asked does not need real documents."""
    repo = Path(tempfile.mkdtemp(prefix="earshot-eval-"))
    (repo / "README.md").write_text(
        "# Toy kernel\nBoots with Limine. Scheduling policies: FCFS, RR, priority. FAT32 files.\n")
    return repo


def run_dialogues(model, workers, only, repo):
    repository = Repository(repo.expanduser().resolve() if repo else fixture_repo())
    claude = Claude(model)
    cases = [c for c in DIALOGUES if not only or c[0] == only]
    jobs = [(i, p) for i, (_, _, talk) in enumerate(cases) for p in converse(talk)]
    with ThreadPoolExecutor(workers) as pool:
        # A failed call raises and ends the run: its result would mean nothing.
        replies = list(pool.map(
            lambda job: (job[0], job[1], claude.ask(job[1], "Dante", repository)), jobs))

    answers = defaultdict(list)
    for i, passage, reply in replies:
        if reply is not None:
            answers[i].append((passage, reply))
    totals, failures = defaultdict(lambda: [0, 0]), []
    for i, (category, expected, talk) in enumerate(cases):
        ok = bool(answers[i]) == expected
        totals[category][0] += ok
        totals[category][1] += 1
        if not ok:
            reply = answers[i][0][1].replace("\n", " ")[:160] if answers[i] else "(silent)"
            said = " / ".join(text for _, text in talk)
            failures.append(f"FAIL [{category}] {'answer' if expected else 'silence'} expected\n"
                            f"     said:  {said}\n     reply: {reply}")
    print("\n".join(failures))
    for category, (ok, total) in totals.items():
        print(f"{category:14}{ok:3}/{total}")
    passed = sum(ok for ok, _ in totals.values())
    for i, found in sorted(answers.items()):
        if len(found) > 1:
            print(f"TWICE said:  {' / '.join(text for _, text in cases[i][2])}")
    repeated = sum(len(a) > 1 for a in answers.values())
    print(f"TOTAL {passed}/{len(cases)} | {len(jobs)} calls to {model} | "
          f"{repeated} conversations answered more than once")
