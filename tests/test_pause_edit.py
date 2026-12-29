import tempfile
import unittest
import wave
from pathlib import Path

from tools import pause_edit


class PauseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.src = Path(folder.name) / "input.wav"
        self.out = self.src.with_name("output.wav")
        times = [dict(line_id="R5", start=0, end=.3), dict(line_id="R1", start=.5, end=.8)]
        self.take = dict(sha256="a"*64, sample_rate=44100, timings=times, duration=.8,
                         parts=[dict(row, part=1) for row in times])
        self.pause = dict(line_id="R5", part=1, after=.72, reason="Ждём ответа")
        self.speech = b"\x7e\x25"*13230

    def write(self, silent):
        with wave.open(str(self.src), "wb") as src:
            src.setparams((1, 2, 44100, 0, "NONE", "NONE"))
            src.writeframes(self.speech + (bytes(17640) if silent else self.speech[:17640]) + self.speech)

    def test_only_silence_added_and_following_speech_moved(self):
        self.write(True)
        review = pause_edit.edit(self.take, self.src, [self.pause], self.out)
        with wave.open(str(self.out), "rb") as out:
            data = out.readframes(out.getnframes())
        self.assertEqual(data, self.speech + bytes(31752*2) + self.speech)
        self.assertEqual(review["timings"][1]["start"], 1.02)
        self.assertIsNone(review["verdict_after"])
        self.assertEqual(self.take["timings"][1]["start"], .5)
        self.assertEqual(pause_edit.digest(self.out), review["sha256"])

    def test_reject_voiced_gap_and_duplicate_or_shorter_pause(self):
        self.write(False)
        for changes in [[self.pause], [self.pause]*2, [dict(self.pause, after=.1)]]:
            with self.assertRaises(ValueError):
                pause_edit.edit(self.take, self.src, changes, self.out)
            self.assertFalse(self.out.exists())
