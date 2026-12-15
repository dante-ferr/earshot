"""Utterances end on a pause, or at once when the listener asks to cut."""

import unittest
from unittest import mock

import numpy as np

from earshot.audio.segmenter import Segmenter
from earshot.audio.sources import CHUNK


def ticks_of(segmenter, chunks):
    with mock.patch("earshot.audio.segmenter.get_speech_timestamps") as vad:
        vad.side_effect = lambda buffer, options: [{"start": 0, "end": len(buffer)}]
        return list(segmenter.segment(chunks))


class SegmenterTest(unittest.TestCase):
    def test_speech_stays_open_until_the_pause(self):
        segmenter = Segmenter(1.5)
        ticks = ticks_of(segmenter, [np.ones(CHUNK, np.float32) for _ in range(4)])
        self.assertTrue(all(tick.speaking and tick.utterance is None for tick in ticks))
        self.assertGreater(len(ticks[-1].partial), 0)

    def test_a_cut_ends_the_utterance_without_silence(self):
        segmenter = Segmenter(1.5)
        chunks = [np.ones(CHUNK, np.float32) for _ in range(4)]

        def produce():
            for index, chunk in enumerate(chunks):
                if index == 2:
                    segmenter.cut()
                yield chunk

        ticks = ticks_of(segmenter, produce())
        self.assertTrue(ticks[2].cut)
        self.assertIsNotNone(ticks[2].utterance)
        self.assertFalse(ticks[2].speaking)
        self.assertTrue(ticks[3].speaking)
        self.assertIsNone(ticks[3].utterance)
