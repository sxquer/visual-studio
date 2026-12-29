"""Проверки сквозной привязки партитуры к мастер-файлу."""
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import narration as n
from tools import visual as v


class NarrationTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.story = dict(revision="v1")
        self.lines = {"R9": dict(text="Всё ещё здесь?"), "R2": dict(text="Да.")}
        self.rows = [dict(line_id="R9", text="[softly] Всё ещё [short pause] зде́сь?", direction="Приглушённо"),
                     dict(line_id="R2", text="Да.", direction="Уверенно")]
        self.score = dict(revision="v1", model="elevenlabs_v4", voice="Тест", lines=self.rows)
        v.save(self.root / "score.json", self.score)
        self.path = self.root / "narration.wav"
        with wave.open(str(self.path), "wb") as out:
            out.setparams((1, 3, 48000, 0, "NONE", "PCM"))
            out.writeframes(b"\x00\x11\x02" * 48000)
        self.take = dict(revision="v1", sha256=n.digest(self.path), duration=1, channels=1, sample_rate=48000,
                         score_sha256=n.check_score(self.root, self.story, self.lines),
                         timings=[dict(line_id="R9", start=0, end=.5), dict(line_id="R2", start=.7, end=1)],
                         parts=[dict(line_id="R9", part=1, start=0, end=.1),
                                dict(line_id="R9", part=2, start=.2, end=.5),
                                dict(line_id="R2", part=1, start=.7, end=1)],
                         listening="Тест")

    def check(self, **changes):
        v.save(self.root / "narration.json", {**self.take, **changes})
        return n.check_narration(self.root, self.story, self.lines)

    def test_intent_per_line_word_order_and_clean_markup(self):
        first, second = self.rows
        for edit in (dict(revision="v2"), dict(voice=""), dict(model="scratch"),
                     dict(lines=[second, first]), dict(lines=[first]), dict(lines=[first, first]),
                     dict(lines=[dict(first, direction=""), second]),
                     dict(lines=[first, dict(second, text="Да. Да.")]),
                     dict(lines=[dict(first, text="[quiet Всё ещё здесь?"), second]),
                     dict(lines=[first, dict(second, text="[softly] [ ] Да.")])):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                v.save(self.root / "score.json", {**self.score, **edit})
                n.check_score(self.root, self.story, self.lines)

    def test_full_length_non_overlapping_non_numeric_or_missing_lines(self):
        first, second = self.take["timings"]
        for rows in ([second, first], [first], [first, first], [dict(first, start=-1), second],
                     [first, dict(second, end=2)], [dict(first, end=.8), second],
                     [dict(first, start=float("nan")), second], [first, dict(second, start=True)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.check(timings=rows)
        for change in (dict(revision="v2"), dict(sha256="x"*64), dict(score_sha256="a"*64),
                       dict(channels=True), dict(sample_rate=8000), dict(duration=float("inf")),
                       dict(duration=False), dict(listening="")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.check(**change)

    def test_wave_bytes_header_duration_and_empty_line(self):
        self.check()
        n.check_audio(self.root)
        for edit in (dict(channels=2), dict(sample_rate=44100), dict(duration=1.2), dict(sha256="a"*64)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.check(**edit)
                n.check_audio(self.root)
        full = self.path.read_bytes()
        for data in (b"bad", full[:-7], full[:-48000] + bytes(48000)):
            self.path.write_bytes(data)
            self.check(sha256=n.digest(self.path))
            with self.assertRaises(ValueError):
                n.check_audio(self.root)

    def test_parts_in_line_order_and_inside_measured_boundaries(self):
        a, b, c = self.take["parts"]
        for rows in (None, [], [a, b], [b, a, c], [a, b, c, c], [dict(a, part=True), b, c],
                     [a, dict(b, start=.09), c], [dict(a, start=.01), b, c], [a, b, dict(c, end=.9)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.check(parts=rows)

    def test_critic_must_explain_each_added_pause_and_verify_outcome(self):
        source = self.check()
        a, b, c = source["parts"]
        pause = dict(line_id="R9", part=1, before=.1, after=.2, reason="Дать время узнать голос")
        issue = dict(line_id="R9", before="Слова слиплись", action="Развести", after="Слышны оба")
        review = dict(source, source_sha256=source["sha256"], sha256="a"*64,
                      verdict_before="revise", verdict_after="pass", critique=[issue],
                      parts=[a, dict(b, start=.3), c], pauses=[pause])
        v.save(self.root / "performance.json", review)
        self.assertEqual(n.check_performance(self.root, source), review)
        for edit in (dict(source_sha256="f"*64), dict(score_sha256="a"*64),
                     dict(critique=[]), dict(critique=[dict(issue, line_id="R5")]),
                     dict(critique=[dict(issue, action="")]), dict(verdict_after="retake"),
                     dict(verdict_before=""), dict(verdict_after="revise"),
                     dict(parts=[dict(a, end=.5), c]), dict(pauses=[], unchanged_reason="Ошибка"),
                     dict(pauses=[pause, pause]), dict(pauses=[dict(pause, part=4)]),
                     dict(pauses=[dict(pause, reason="")]), dict(pauses=[dict(pause, before=0)]),
                     dict(pauses=[dict(pause, after=.206)]), dict(sha256=source["sha256"])):
            v.save(self.root / "performance.json", {**review, **edit})
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                n.check_performance(self.root, source)
        unchanged = dict(source, source_sha256=source["sha256"], verdict_before="pass",
                         verdict_after="pass", critique=[issue], pauses=[])
        v.save(self.root / "performance.json", unchanged)
        with self.assertRaisesRegex(ValueError, "unchanged_reason"):
            n.check_performance(self.root, source)
        v.save(self.root / "performance.json", dict(unchanged, unchanged_reason="Вопрос уже слышен"))
        n.check_performance(self.root, source)

    def test_anchors_share_the_same_master_and_exact_times(self):
        take = self.check()
        movie = dict(narration_sha256=take["sha256"], fps=24, frames=24, timings=take["timings"])
        n.check_sync(movie, take)
        n.check_sync(dict(movie, frames=25), take)
        first, second = take["timings"]
        for edit in (dict(narration_sha256="a"*64), dict(frames=26), dict(frames=22),
                     dict(timings=[dict(first, end=.49), second])):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                n.check_sync({**movie, **edit}, take)
