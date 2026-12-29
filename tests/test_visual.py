import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tools import visual as v


class StudioTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.src = self.work / "test.txt"
        self.src.write_text("Привет!\nСлышишь?\n\n— Слышу. </script>", encoding="utf8")
        self.pr = self.work / "ep"
        cm = contextlib.redirect_stdout(io.StringIO())
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        v.init(self.src, self.pr)
        self.update()

    def update(self):
        p = self.pr / "plan.json"
        plan = v.read(p)
        plan["concept"] = "Зов"
        beats, silent = [], []
        for shot in plan["shots"]:
            shot.update(kind="memory", image="Нить", intent="Связь", change="Дрожит",
                        transition="Тень", sound="Пауза", avoid="Лицо")
            beats.append(dict(id=shot["beat"], before="а", event="б", pull="в", withhold="г", test="д"))
            silent.append(dict(id=shot["id"], question="Что?", visible="Шаг", cue=""))
            (self.pr / "frames" / (shot["id"] + ".svg")).write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><circle r=".4"/></svg>')
        v.save(p, plan)
        v.save(self.pr / "beats.json", dict(beats=beats))
        v.save(self.pr / "silent.json", dict(shots=silent))
        (self.pr / "concept.md").write_text("Выбор", encoding="utf8")

    def accept(self, through=6):
        for n in range(1, through+1):
            v.accept(self.pr, n, "Проверено")

    def review(self, result):
        v.save(self.pr / "review.json", dict(method="С титрами", retelling="Позвали",
               result=result, limits="Агент", findings=[], sample=v.snapshot(self.pr, 6)))
        (self.pr / "handover.md").write_text("Снять", encoding="utf8")

    def test_preserve_and_escape(self):
        d = v.reader(v.load(self.pr))
        self.assertEqual(' '.join(c["caption"] for c in d["cards"]), "Привет! Слышишь? — Слышу. </script>")
        self.assertEqual(v.render("view.html", d).count("</script>"), 1)
        self.assertEqual(set(d), {"cards", "images"})
        with self.assertRaises(ValueError):
            v.init(self.src, self.pr)

    def test_must_not_skip(self):
        with self.assertRaises(ValueError):
            v.accept(self.pr, 2, "Рано")
        with self.assertRaises(ValueError):
            v.build(self.pr, self.work / "premature")

    def test_invalidate_from_first_change(self):
        self.accept()
        (self.pr / "concept.md").write_text("Другая идея", encoding="utf8")
        self.assertEqual(len(v.current(self.pr)), 2)
        with self.assertRaises(ValueError):
            v.build(self.pr, self.work / "old")
        v.accept(self.pr, 3, "Заново")
        self.assertEqual(len(v.current(self.pr)), 3)

    def test_outdated_source(self):
        path = self.pr / "story.json"
        path.write_bytes(path.read_bytes()+b" ")
        with self.assertRaises(ValueError):
            v.load(self.pr)

    def test_bad_plan(self):
        p = self.pr / "plan.json"
        for edit in (dict(lines=["R2", "R1"]), dict(lines=["R1"]), dict(lines=["R3"]),
                     dict(lines=["R1", "R1"]), dict(kind="archive"), dict(seconds=4), dict(sources=["E01"])):
            data = v.read(p)
            old = p.read_bytes()
            data["shots"][0].update(edit)
            v.save(p, data)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                v.load(self.pr)
            p.write_bytes(old)

    def test_no_script(self):
        path = self.pr/"frames/S01.svg"
        path.write_text(path.read_text().replace("<circle", '<circle onload="alert(1)"'))
        with self.assertRaises(ValueError):
            v.load(self.pr)
        path.unlink()
        with self.assertRaises(ValueError):
            v.load(self.pr)

    def test_no_spoiler(self):
        p = self.pr / "silent.json"
        data = v.read(p)
        data["shots"][0].update(cue="рано", cue_at="R3")
        v.save(p, data)
        with self.assertRaises(ValueError):
            v.load(self.pr)

    def test_no_premature_release(self):
        self.accept()
        self.review("revise")
        v.accept(self.pr, 7, "Есть сбой")
        with self.assertRaises(ValueError):
            v.accept(self.pr, 8, "Передать")

    def test_outdated_review(self):
        self.accept()
        self.review("pass")
        (self.pr / "frames/S01.svg").write_bytes((self.pr / "frames/S01.svg").read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            v.load(self.pr, 7)

    def test_full(self):
        self.accept()
        self.review("pass")
        v.accept(self.pr, 7, "Прочитано")
        v.accept(self.pr, 8, "Передать")
        out = self.work / "out"
        v.build(self.pr, out, True)
        self.assertEqual({x.name for x in out.iterdir()}, {"package.json","shots.csv","view.html","index.html"})
        self.assertEqual(v.cell("=A1"), "'=A1")
        self.assertNotIn("withhold", (out / "view.html").read_text(encoding="utf8"))

    def test_text_needs_reason_and_exception(self):
        path = self.pr / "frames/S01.svg"
        path.write_text(path.read_text().replace("</svg>", "<text>ПРИВЕТ</text></svg>"))
        with self.assertRaises(ValueError):
            v.load(self.pr)
        data = dict(S01=dict(text=["ПРИВЕТ"], purpose="prop", loss="Улика"))
        p = self.pr / "lettering.json"
        v.save(p, data)
        with self.assertRaises(ValueError):
            v.load(self.pr)
        data["S01"].update(purpose="exception", why_cc_insufficient="Сравнить два написания")
        v.save(p, data)
        v.load(self.pr)
        path.write_text(path.read_text().replace("ПРИВЕТ", "Пока"))
        with self.assertRaises(ValueError):
            v.load(self.pr)

    def test_reader_matches_published_files(self):
        root = Path(__file__).resolve().parents[1] / "examples/znakomy-golos"
        data = v.load(root, 7)
        html = v.render("view.html", v.reader(data))
        self.assertIn("captions=false", html)
        self.assertEqual(html, (root / "preview/view.html").read_text(encoding="utf8"))
        self.assertEqual(v.render("desk.html", data), (root / "preview/index.html").read_text(encoding="utf8"))
        self.assertEqual([k for k,r in data["lettering"].items() if r["purpose"]=="exception"], ["R41"])
        self.assertEqual(len(v.reader(data)["cards"]), 120)

    def test_checkpoints_survive_incomplete_redraw(self):
        self.accept()
        (self.pr / "frames/S01.svg").unlink()
        self.assertEqual(len(v.current(self.pr)), 5)

    def test_episode(self):
        path = Path(__file__).resolve().parents[1] / "examples/znakomy-golos"
        data = v.load(path)
        self.assertEqual(data["story"]["revision"],"e3441e4325de2982")
        self.assertEqual(len(data["story"]["lines"]),60)
        deck = v.reader(data)
        original = " ".join(line["text"] for line in data["story"]["lines"])
        self.assertEqual(" ".join(card["caption"] for card in deck["cards"]).split(),original.split())
        self.assertTrue(all(len(c["caption"].splitlines()) <= 2 for c in deck["cards"]))
        self.assertEqual(len(set(c["shot"] for c in deck["cards"])),30)
        self.assertEqual(len(set(c["frame"] for c in deck["cards"] if c["shot"]==15)),2)
