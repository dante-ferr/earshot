"""Tricky ways of asking, replayed against the trigger logic (no audio, no Claude).

The spoken lines are in Portuguese, the default language of earshot.
"""

import unittest

from earshot.trigger.gatherer import PassageGatherer
from earshot.trigger.phrase import TriggerPhrase

QUESTION = "Como funciona o boot?"


def converse(lines, phrase="Dante", speech=3.0):
    """Replay [(silence before in s, text)] and return the passages sent."""
    gatherer, now, passages = PassageGatherer(TriggerPhrase(phrase)), 0.0, []

    def wait(until, speaking):
        nonlocal now
        while now < until:
            now += 0.5
            if passage := gatherer.poll(now, speaking):
                passages.append(passage)

    for silence, text in lines:
        start = now + silence
        wait(start, speaking=False)
        wait(start + speech, speaking=True)
        gatherer.feed(text, start, now)
    wait(now + 30, speaking=False)
    return passages


def everything(passage):
    return " ".join(passage.before + passage.already_sent + passage.new)


class PassageGathererTest(unittest.TestCase):
    def assert_reaches_claude(self, *lines, **options):
        """Some passage must hold both the trigger and the question."""
        passages = converse(lines, **options)
        self.assertTrue(
            any(QUESTION.rstrip("?") in everything(p) and "ante" in everything(p) for p in passages),
            [everything(p) for p in passages],
        )
        return passages

    def test_direct(self):
        self.assertEqual(len(self.assert_reaches_claude((0, f"Dante, {QUESTION}"))), 1)

    def test_delay_after_name(self):
        for delay in (2, 5, 8, 12, 20):
            with self.subTest(delay=delay):
                self.assert_reaches_claude((0, "Dante."), (delay, QUESTION))

    def test_preamble(self):
        self.assert_reaches_claude((0, "Dante, eu tenho uma dúvida sobre o código."), (3, QUESTION))

    def test_asking_leave_to_ask(self):
        self.assert_reaches_claude((0, "Dante, posso te perguntar uma coisa?"), (4, QUESTION))

    def test_long_thinking_pause(self):
        self.assert_reaches_claude((0, "Dante, deixa eu formular a pergunta."), (18, QUESTION))

    def test_explanation_in_the_middle(self):
        self.assert_reaches_claude((0, "Dante, a gente estava olhando o kernel,"),
                                   (2, "e viu que ele usa o Limine."), (3, QUESTION))

    def test_very_long_explanation(self):
        lines = [(0, "Dante, deixa eu explicar.")] + [(2, f"Parte {i}.") for i in range(20)]
        self.assert_reaches_claude(*lines, (2, QUESTION))

    def test_slow_explanation_with_long_pauses(self):
        lines = [(0, "Dante.")] + [(9, f"Parte {i}.") for i in range(3)]
        self.assert_reaches_claude(*lines, (9, QUESTION))

    def test_interrupted_after_name(self):
        self.assert_reaches_claude((0, "Dante."), (2, "Só um momento."), (10, QUESTION))

    def test_question_before_name(self):
        for gap in (2, 5, 15):
            with self.subTest(gap=gap):
                self.assert_reaches_claude((0, QUESTION), (gap, "Dante?"))

    def test_name_last(self):
        self.assert_reaches_claude((0, f"{QUESTION[:-1]}, Dante."))

    def test_name_in_the_middle(self):
        self.assert_reaches_claude((0, f"Então, Dante, {QUESTION}"))

    def test_spellings_of_the_name(self):
        for name in ("DANTE", "Dânte", "Dantes", "Danti", "Danchi", "Dantchi", "Ganchi", "Banchi"):
            with self.subTest(name=name):
                self.assertTrue(converse([(0, f"{name}, {QUESTION}")]))

    def test_phrase_with_punctuation_inside(self):
        self.assertTrue(converse([(0, f"Ok, computer. {QUESTION}")], phrase="ok computer"))

    def test_second_question(self):
        passages = converse([(0, f"Dante, {QUESTION}"), (10, "Dante, e o escalonador?")])
        self.assertEqual(passages[-1].new, ["Dante, e o escalonador?"])

    def test_no_trigger(self):
        self.assertEqual(converse([(0, QUESTION), (2, "Diante disso, seguimos.")]), [])

    def test_repeated_name_is_the_spelling_hint(self):
        phrase = TriggerPhrase("Dante")
        for line in ("Dante, dante", "Dante, Dante?", "Dante, Dante? Dante.", "DANTE. Dante."):
            with self.subTest(line=line):
                self.assertTrue(phrase.hint_echo(line))
        self.assertFalse(phrase.hint_echo("Dante."))
        self.assertFalse(phrase.hint_echo("Dante, como funciona o boot?"))
        self.assertFalse(phrase.hint_echo("Dante, e aí, Dante?"))

    def test_similar_words_do_not_trigger(self):
        for word in ("diante", "antes", "tanto", "durante", "dança", "gente", "banco", "bando"):
            with self.subTest(word=word):
                self.assertEqual(converse([(0, f"Isso é {word} disso.")]), [])

    def test_stops_following(self):
        passages = converse([(0, f"Dante, {QUESTION}"), (30, "Vamos para o próximo item.")])
        self.assertEqual(len(passages), 1)

    def test_following_is_capped(self):
        chatter = [(8, f"Conversa {i}.") for i in range(30)]
        passages = converse([(0, f"Dante, {QUESTION}"), *chatter])
        self.assertLessEqual(len(passages), 7)

    def test_nonstop_talk_is_still_sent(self):
        passages = converse([(0, "Dante, escuta.")] + [(0.5, f"Parte {i}.") for i in range(40)])
        self.assertGreater(len(passages), 1)
