"""Проверка карты якорей и локальной видеопробы 2.3."""
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import anchors, visual


class AnchorsTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.story = dict(revision="v1", lines=[dict(line_id="R9"), dict(line_id="R2")])
        self.lines = {r["line_id"]: r for r in self.story["lines"]}
        self.sources = {"E1": dict(status="verified"), "E2": dict(status="lead")}
        self.pair = dict(resonance=dict(decisions=[
            dict(idea="D1", verdict="try"), dict(idea="D2", verdict="cut"),
            dict(idea="D3", verdict="reserve"), dict(idea="D4", verdict="revise")]))
        a = dict(id="A1", start=3, end=9, reveal=4, cue="R9", sources=["E1"], ideas=[],
                 guide=[1, 120], title="Письмо", task="Вызвать вопрос", status="Макет",
                 before="Конверт", change="Поворот", hold="Штамп", limit="Без даты", test="Откуда?")
        b = dict(a, id="A2", start=15, end=21, reveal=18, cue="R2", sources=[], ideas=["D1"])
        self.data = dict(revision="v1", fps=12, width=160, height=90, frames=24, sha256="f"*64,
                         voice="Проба", timings=[dict(line_id="R9", start=.25, end=.75),
                                               dict(line_id="R2", start=1.25, end=1.75)],
                         anchors=[a, b], gaps=[[0, 3], [9, 15], [21, 24]])

    def check(self, **changes):
        visual.save(self.root / "anchors.json", {**self.data, **changes})
        return anchors.check_anchors(self.root, self.story, self.lines, self.sources, self.pair)

    def test_map_does_not_require_local_video_and_preserves_extra_fields(self):
        self.assertEqual(self.check(notes="Для проверки"), dict(self.data, notes="Для проверки"))

    def test_revision_dimensions_frames_and_hash(self):
        for edit in (dict(revision="v2"), dict(width=159), dict(height=0), dict(fps=0),
                     dict(fps=12.0), dict(frames=True), dict(frames=-1), dict(voice=" "),
                     dict(sha256="e"*63), dict(sha256="g"*64)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.check(**edit)

    def test_all_lines_once_in_story_order_with_nonoverlapping_times(self):
        a, b = self.data["timings"]
        for rows in ([b, a], [a], [a, a], [a, b, dict(b, line_id="R3")],
                     [dict(a, start=-.01), b], [dict(a, end=True), b], [dict(a, end=.25), b],
                     [a, dict(b, start=.7)], [a, dict(b, end=2.1)], [a, dict(b, end=float("nan"))]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.check(timings=rows)
        self.check(timings=[a, dict(b, start=.75, end=2)])

    def test_half_open_anchors_and_reveal_tolerance(self):
        a, b = self.data["anchors"]
        for edit in (dict(start=3.0), dict(start=5), dict(end=4), dict(reveal=True), dict(reveal=9),
                     dict(start=-1), dict(end=16), dict(cue="R2"), dict(cue="R3"),
                     dict(title=" "), dict(task=None), dict(test=[])):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.check(anchors=[dict(a, **edit), b])
        self.check(anchors=[dict(a, end=15), b], gaps=[[0, 3], [21, 24]])
        for rows in ([], [b, a], [a, dict(b, id="A1")], [a, dict(b, end=25)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.check(anchors=rows)
        # Время реплики в кадрах от 5 до 6. На границах допуск в один кадр.
        self.data["timings"][0].update(start=5/12, end=6/12)
        for n in (4, 7):
            self.check(anchors=[dict(a, reveal=n), b])
        for n in (3, 8):
            with self.assertRaisesRegex(ValueError, "вне реплики"):
                self.check(anchors=[dict(a, reveal=n), b])

    def test_exact_complement_with_at_least_one_gap(self):
        for gaps in ([], [[9, 15]], [[0, 3], [9, 15], [20, 24]], [[0, 3], [9, 13], [13, 15], [21, 24]],
                     [[0.0, 3], [9, 15], [21, 24]], list(reversed(self.data["gaps"]))):
            with self.subTest(gaps=gaps), self.assertRaisesRegex(ValueError, "gaps"):
                self.check(gaps=gaps)
        a, b = self.data["anchors"]
        self.check(anchors=[dict(a, start=0), dict(b, end=24)], gaps=[[9, 15]])
        with self.assertRaisesRegex(ValueError, "gaps"):
            self.check(anchors=[dict(a, start=0, end=24)], gaps=[])

    def test_verified_sources_or_approved_ideas_and_valid_guide(self):
        a, b = self.data["anchors"]
        for edit in (dict(sources=[]), dict(sources=["E1", "E2"]), dict(sources=["E3"]),
                     dict(sources=["E1"]*2), dict(ideas=["D1"]*2), dict(ideas="D1"),
                     dict(ideas=["D2"]), dict(ideas=["D3"]), dict(ideas=["D4"]), dict(ideas=["D5"]),
                     dict(guide=[]), dict(guide=[0]), dict(guide=[121]), dict(guide=[1, 1]),
                     dict(guide=[True]), dict(guide=[1.5])):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.check(anchors=[dict(a, **edit), b])

    def test_missing_or_changed_video(self):
        self.check()
        with self.assertRaisesRegex(ValueError, "локальный anchors.mp4"):
            anchors.check_video(self.root)
        (self.root / "anchors.mp4").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "sha256"):
            anchors.check_video(self.root)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Нужны FFmpeg и ffprobe")
    def test_real_video_metadata_and_sampled_pixels(self):
        encoders = subprocess.check_output(["ffmpeg", "-v", "error", "-encoders"])
        if b"libx264 " not in encoders:
            self.skipTest("Нужен кодировщик libx264")
        path = self.root / "anchors.mp4"
        pattern = ("color=black:size=160x90:rate=12:duration=2,"
                   "drawbox=color=white:t=fill:enable='between(n,3,8)+between(n,15,20)'")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", pattern,
                        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=2",
                        "-c:v", "libx264", "-c:a", "aac", path], check=True)
        self.data["sha256"] = visual.sha(path.read_bytes())
        self.check()
        anchors.check_video(self.root)
        for edit, reason in ((dict(width=162), "размер"), (dict(fps=11), "частота"),
                             (dict(frames=25, gaps=[[0, 3], [9, 15], [21, 25]]), "число кадров")):
            self.check(**edit)
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, reason):
                anchors.check_video(self.root)
        a, b = self.data["anchors"]
        self.check(anchors=[a], gaps=[[0, 3], [9, 24]])
        with self.assertRaisesRegex(ValueError, "чёрный промежуток"):
            anchors.check_video(self.root)
        self.check(anchors=[dict(a, end=15), b], gaps=[[0, 3], [21, 24]])
        with self.assertRaisesRegex(ValueError, "изображение"):
            anchors.check_video(self.root)
        original = path.rename(self.root / "source.mp4")
        for audio, reason in ((["-an"], "AAC"), (["-c:a", "aac", "-af", "atrim=end=0.5"], "звука")):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", original, "-c:v", "copy",
                            *audio, path], check=True)
            self.check(sha256=visual.sha(path.read_bytes()))
            with self.subTest(audio=audio), self.assertRaisesRegex(ValueError, reason):
                anchors.check_video(self.root)
