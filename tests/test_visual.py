import contextlib
import io
import subprocess
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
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
        module = patch.object(v, "anchor_tools")
        self.anchors = module.start().return_value
        self.addCleanup(module.stop)
        self.anchors.check_anchors.side_effect = lambda root, *_: v.read(root / "anchors.json")
        self.anchors.check_video.side_effect = lambda root: (root / "anchors.mp4").read_bytes()
        self.update()

    def update(self):
        ev = self.pr / "evidence.json"
        evidence = v.read(ev)
        evidence["reviews"] = [dict(role=k, sources=[], finding="Вымысел", gap="Нет архива")
                               for k in ("documents", "objects", "witnesses")]
        v.save(ev, evidence)
        thread = dict(id="C1", setup="R1", payoff="R3", sources=[], need="Зов",
                      shift="Отклик", gesture="Взгляд", risk="Рано")
        decision = dict(idea="D1", verdict="try", reason="Ясно")
        idea = dict(id="D1", title="Зов", kind="broll", mode="fiction", thread="C1", sources=[],
                    start="R1", reveal="R2", basis="Вымысел", limit="Постановка", before="Шар",
                    action="Касание", after="Шевельнулся", gain="Кто-то рядом", assets="Реквизит",
                    fallback="Нить", test="Кто?", method="Макро")
        v.save(self.pr / "derivatives.json", dict(ideas=[idea]))
        v.save(self.pr / "resonance.json", dict(threads=[thread], decisions=[decision],
               reviewed_sha256=v.sha((self.pr / "derivatives.json").read_bytes())))
        story = v.read(self.pr / "story.json")
        score = dict(revision=story["revision"], model="elevenlabs_v4", voice="Тест",
                     lines=[dict(row, direction="Чётко") for row in story["lines"]])
        score["lines"][0]["text"] = "[warmly] Приве́т!"
        v.save(self.pr / "score.json", score)
        with wave.open(str(self.pr / "narration.wav"), "wb") as stream:
            stream.setparams((1, 2, 48000, 0, "NONE", "PCM"))
            stream.writeframes(b"\x03\0" * (48000 * 3))
        timings = [dict(line_id=row["line_id"], start=i, end=i+.85) for i, row in enumerate(story["lines"])]
        audio = v.sha((self.pr / "narration.wav").read_bytes())
        v.save(self.pr / "narration.json", dict(revision=story["revision"], sha256=audio,
               score_sha256=v.sha((self.pr / "score.json").read_bytes()), timings=timings,
               parts=[dict(t, part=1) for t in timings],
               sample_rate=48000, channels=1, duration=3, listening="Тест"))
        (self.pr / "performance.wav").write_bytes((self.pr / "narration.wav").read_bytes())
        v.save(self.pr / "performance.json", dict(v.read(self.pr / "narration.json"),
               source_sha256=audio, verdict_before="pass", verdict_after="pass",
               critique=[dict(line_id="R1", before="Мягкий вопрос", action="Оставить", after="Тот же тон")],
               pauses=[], unchanged_reason="Уже слышно ожидание"))
        v.save(self.pr / "anchors.json", dict(test="Видимый отклик", timings=timings,
               fps=24, frames=72, narration_sha256=audio, sha256=v.sha(b"local-video-only")))
        (self.pr / "anchors.mp4").write_bytes(b"local-video-only")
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

    def accept(self, through=10):
        for n in range(1, through+1):
            v.accept(self.pr, n, "Проверено")

    def review(self, result):
        v.save(self.pr / "review.json", dict(method="С титрами", retelling="Позвали",
               result=result, limits="Агент", findings=[],
               sample=v.snapshot(self.pr, v.board_stage(v.pipeline(self.pr)))))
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
        self.assertEqual(len(v.current(self.pr)), 6)
        with self.assertRaises(ValueError):
            v.build(self.pr, self.work / "old")
        v.accept(self.pr, 7, "Заново")
        self.assertEqual(len(v.current(self.pr)), 7)

    def test_pair_stage_cli(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", v.__file__, args[0], self.pr, *args[1:]],
                                  capture_output=True, text=True, check=True).stdout
        status = run("status")
        self.assertIn("2.1 archivist + document_researcher, object_researcher, witness_researcher ←", status)
        self.assertIn("2.4 silent_dramaturg", status)
        self.assertIn("2.8 board_artist", status)
        self.assertIn("2.9 first_viewer", status)
        self.assertIn("2.10 production_editor", status)
        run("accept", "1", "--note", "Проверено")
        self.assertIn("2.2 material_director + resonance_editor ←", run("status"))
        run("check", "2.2")
        run("accept", "2.2", "--note", "Проверено")
        self.assertIn("2.2.1 narration_director ←", run("status"))
        self.assertIn(v.sha((self.pr / "score.json").read_bytes()), run("score"))
        self.assertEqual(run("score", "--text"), "[warmly] Приве́т!\n\nСлышишь?\n\n— Слышу. </script>")
        run("check", "2.2.1")
        run("accept", "2.2.1", "--note", "Озвучка проверена")
        self.assertIn("2.2.2 intonation_critic ←", run("status"))
        run("check", "2.2.2")
        run("accept", "2.2.2", "--note", "Критик проверил интонации")
        self.assertIn("2.3 anchor_director ←", run("status"))
        self.assertEqual(v.stage_number(v.pipeline(self.pr), None), 10)
        self.assertEqual(v.stage_number(v.pipeline(self.pr), "2.10"), 12)
        self.assertEqual(v.stage_number(v.pipeline(self.pr), "3"), 5)
        with self.assertRaises(subprocess.CalledProcessError):
            run("check", "2.11")

    def test_ideas_must_be_reread_before_acceptance(self):
        self.accept(through=1)
        path = self.pr / "derivatives.json"
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            v.accept(self.pr, 2, "Поменялось после проверки")
        review = self.pr / "resonance.json"
        v.save(review, {**v.read(review), "reviewed_sha256": v.sha(path.read_bytes())})
        v.accept(self.pr, 2, "Прочитано повторно")
        self.assertEqual(len(v.current(self.pr)), 2)

    def test_pair_invalidates_later_work(self):
        self.accept()
        self.review("pass")
        for name in ("resonance.json", "derivatives.json"):
            with self.subTest(name=name):
                path = self.pr / name
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                self.assertEqual(len(v.current(self.pr)), 1)
                with self.assertRaises(ValueError):
                    v.load(self.pr, 11)
                path.unlink()
                self.assertEqual(len(v.current(self.pr)), 1)
                with self.assertRaises(OSError):
                    v.accept(self.pr, 2, "Нет файла")
                with self.assertRaises(ValueError):
                    v.accept(self.pr, 3, "Рано")
                path.write_bytes(original)
        self.assertEqual(len(v.current(self.pr)), 10)

    def test_missing_journal_cannot_skip_pair(self):
        self.accept(through=2)
        (self.pr / "stages.json").unlink()
        (self.pr / "derivatives.json").unlink()
        self.assertEqual(v.current(self.pr), [])
        v.accept(self.pr, 1, "Проверено")
        with self.assertRaises(OSError):
            v.accept(self.pr, 2, "Первый этап пройден")
        self.assertEqual(v.read(self.pr / "stages.json")["workflow"], 4)

    def test_anchor_review_before_dramaturg(self):
        self.assertEqual(v.read(self.pr / "stages.json"), dict(workflow=4, accepted=[]))
        self.accept(through=4)
        self.anchors.check_anchors.assert_not_called()
        (self.pr / "beats.json").unlink()
        (self.pr / "anchors.mp4").unlink()
        v.load(self.pr, 5)
        story = v.read(self.pr / "story.json")
        lines = {r["line_id"]: r for r in story["lines"]}
        pair = {key: v.read(self.pr / (key + ".json")) for key in ("resonance", "derivatives")}
        self.anchors.check_anchors.assert_called_once_with(self.pr, story, lines, {}, pair)
        self.anchors.check_video.assert_not_called()
        with self.assertRaises(FileNotFoundError):
            v.accept(self.pr, 5, "Нет видео")
        self.assertEqual(len(v.current(self.pr)), 4)
        with self.assertRaises(ValueError):
            v.accept(self.pr, 6, "Рано")
        (self.pr / "anchors.mp4").write_bytes(b"local-video-only")
        v.accept(self.pr, 5, "Просмотрено")
        with self.assertRaises(FileNotFoundError):
            v.load(self.pr, 6)

    def test_no_generation_before_score_and_no_approval_without_audio(self):
        with self.assertRaisesRegex(ValueError, "2.2"):
            v.score(self.pr)
        self.accept(through=2)
        (self.pr / "narration.wav").unlink()
        v.load(self.pr, 3)
        with self.assertRaisesRegex(ValueError, "локальный narration.wav"):
            v.accept(self.pr, 3, "Без прослушивания")
        (self.pr / "narration.json").unlink()
        self.assertEqual(v.score(self.pr), v.sha((self.pr / "score.json").read_bytes()))
        with self.assertRaisesRegex(ValueError, "предыдущий"):
            v.accept(self.pr, 4, "Через этап")
        (self.pr / "score.json").unlink()
        with self.assertRaises(FileNotFoundError):
            v.score(self.pr)

    def test_new_voice_take_or_new_tag_invalidates_all_dependents(self):
        self.accept()
        for name, remaining in [("score.json", 2), ("narration.json", 2), ("narration.wav", 2),
                                ("performance.json", 3), ("performance.wav", 3), ("anchors.mp4", 4)]:
            with self.subTest(name=name):
                path = self.pr / name
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                self.assertEqual(len(v.current(self.pr)), remaining)
                path.write_bytes(original)
                self.assertEqual(len(v.current(self.pr)), 10)
        score = self.pr / "score.json"
        score.write_text(score.read_text().replace("[warmly]", "[softly]"))
        v.score(self.pr)
        with self.assertRaisesRegex(ValueError, "партитура"):
            v.accept(self.pr, 3, "Старая запись")

    def test_critic_requires_both_wavs_and_anchors_must_use_reviewed_audio(self):
        self.accept(through=3)
        for name in ("narration.wav", "performance.wav"):
            path = self.pr / name
            pcm = path.read_bytes()
            path.unlink()
            v.load(self.pr, 4)  # Переносимый отчёт без звука.
            with self.assertRaisesRegex(ValueError, name):
                v.accept(self.pr, 4, "Нет дубля")
            path.write_bytes(pcm)
        wav = self.pr / "performance.wav"
        wav.write_bytes(wav.read_bytes()[:-2] + b"\x12\0")
        report = self.pr / "performance.json"
        v.save(report, dict(v.read(report), sha256=v.sha(wav.read_bytes()), verdict_before="revise"))
        v.accept(self.pr, 4, "Интонация проверена")
        with self.assertRaisesRegex(ValueError, "другой мастер"):
            v.accept(self.pr, 5, "Ранний дубль")
        anchors = self.pr / "anchors.json"
        v.save(anchors, dict(v.read(anchors), narration_sha256=v.read(report)["sha256"]))
        v.accept(self.pr, 5, "Новый мастер")

    def test_retake_returns_to_narrator_and_requires_new_review(self):
        self.accept(through=5)
        report = self.pr / "performance.json"
        v.save(report, dict(v.read(report), verdict_after="retake"))
        self.assertEqual(len(v.current(self.pr)), 2)
        with self.assertRaisesRegex(ValueError, "новый дубль"):
            v.accept(self.pr, 3, "Тот же дубль")
        wav = self.pr / "narration.wav"
        wav.write_bytes(wav.read_bytes()[:-2] + b"\x12\0")
        digest = v.sha(wav.read_bytes())
        take = self.pr / "narration.json"
        v.save(take, dict(v.read(take), sha256=digest))
        v.accept(self.pr, 3, "Новая запись")
        with self.assertRaisesRegex(ValueError, "Критик слушал другой"):
            v.accept(self.pr, 4, "Старое заключение")
        with self.assertRaisesRegex(ValueError, "предыдущий"):
            v.accept(self.pr, 5, "Пропустить критика")
        v.save(report, dict(v.read(report), verdict_after="pass", source_sha256=digest, sha256=digest))
        (self.pr / "performance.wav").write_bytes(wav.read_bytes())
        v.accept(self.pr, 4, "Прослушали заново")
        self.assertEqual(len(v.current(self.pr)), 4)

    def test_v3_accepts_the_previous_film_and_only_migrates_materials(self):
        journal = self.pr / "stages.json"
        v.save(journal, dict(workflow=3, accepted=[]))
        for name in ("score.json", "narration.json", "narration.wav", "performance.json", "performance.wav"):
            (self.pr / name).unlink()
        v.save(self.pr / "anchors.json", dict(test="Старый ролик без мастера"))
        self.accept(through=8)
        self.review("pass")
        v.accept(self.pr, 9, "Прочитано")
        v.accept(self.pr, 10, "Передать")
        records = v.current(self.pr)
        self.assertEqual(len(records), 10)
        self.assertEqual(v.read(journal)["workflow"], 3)
        with self.assertRaisesRegex(ValueError, "workflow 4"):
            v.score(self.pr)
        v.save(journal, dict(workflow=4, accepted=records))
        self.assertEqual(v.current(self.pr), records[:2])
        with self.assertRaisesRegex(ValueError, "предыдущий"):
            v.accept(self.pr, 5, "Старый ролик")

    def test_anchor_json_alone_retains_approval(self):
        self.accept(through=5)
        (self.pr / "anchors.mp4").unlink()
        (self.pr / "narration.wav").unlink()
        (self.pr / "performance.wav").unlink()
        for n in range(6, 11):
            v.accept(self.pr, n, "Проверено")
        self.review("pass")
        v.accept(self.pr, 11, "Прочитано")
        v.accept(self.pr, 12, "Передать")
        self.assertEqual(len(v.current(self.pr)), 12)
        v.build(self.pr, self.work / "portable", True)
        self.anchors.check_video.assert_called_once_with(self.pr)
        path = self.pr / "anchors.json"
        path.write_bytes(path.read_bytes() + b" ")
        self.assertEqual(len(v.current(self.pr)), 4)
        with self.assertRaisesRegex(ValueError, "предыдущую версию"):
            v.load(self.pr, 11)
        path.unlink()
        self.assertEqual(len(v.current(self.pr)), 4)
        with self.assertRaises(FileNotFoundError):
            v.accept(self.pr, 5, "Нет карты")

    def test_v2_keeps_nine_approvals_and_upgrades_only_common_prefix(self):
        journal = self.pr / "stages.json"
        v.save(journal, dict(workflow=2, accepted=[]))
        (self.pr / "anchors.json").unlink()
        (self.pr / "anchors.mp4").unlink()
        self.accept(through=7)
        self.review("pass")
        v.accept(self.pr, 8, "Прочитано")
        v.accept(self.pr, 9, "Передать")
        self.assertEqual(v.read(journal)["workflow"], 2)
        self.assertEqual(len(v.current(self.pr)), 9)
        self.assertEqual(v.stage_number(v.pipeline(self.pr), "2.9"), 9)
        out = self.work / "v2"
        v.build(self.pr, out, True)
        package = v.read(out / "package.json")
        self.assertIn("derivatives", package)
        self.assertNotIn("anchors", package)
        self.anchors.check_anchors.assert_not_called()
        self.anchors.check_video.assert_not_called()
        records = v.current(self.pr)
        v.save(journal, dict(workflow=3, accepted=records))
        self.assertEqual(v.current(self.pr), records[:2])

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
        v.accept(self.pr, 11, "Есть сбой")
        with self.assertRaises(ValueError):
            v.accept(self.pr, 12, "Передать")

    def test_outdated_review(self):
        self.accept()
        self.review("pass")
        (self.pr / "frames/S01.svg").write_bytes((self.pr / "frames/S01.svg").read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            v.load(self.pr, 11)

    def test_review_can_return_to_pair_anchors_and_board(self):
        self.review("revise")
        path = self.pr / "review.json"
        data = v.read(path)
        data["findings"] = [dict(shot="S01", observation="Сбой", action="Уточнить", return_to=n)
                            for n in [2, "2.2.1", "2.2.2", 3, 8, "2.8"]]
        v.save(path, data)
        v.load(self.pr, 11)
        data["findings"][0]["return_to"] = 9
        v.save(path, data)
        with self.assertRaises(ValueError):
            v.load(self.pr, 11)

    def test_full(self):
        self.accept()
        self.review("pass")
        v.accept(self.pr, 11, "Прочитано")
        v.accept(self.pr, 12, "Передать")
        out = self.work / "out"
        v.build(self.pr, out, True)
        self.assertEqual({x.name for x in out.iterdir()}, {"package.json","shots.csv","view.html","index.html"})
        self.assertEqual(v.cell("=A1"), "'=A1")
        view = (out / "view.html").read_text(encoding="utf8")
        self.assertNotIn("withhold", view)
        package = v.read(out / "package.json")
        for key in ("resonance", "derivatives", "narration", "performance", "anchors"):
            self.assertEqual(package[key], v.read(self.pr / (key + ".json")))
            self.assertNotIn(key, view)
        desk = (out / "index.html").read_text(encoding="utf8")
        self.assertIn("Видимый отклик", desk)
        self.assertNotIn("Видимый отклик", view)
        self.assertNotIn("local-video-only", desk)
        self.assertNotIn("Взгляд", view)
        self.assertNotIn("Кто-то рядом", view)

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
        self.assertEqual(len(v.current(self.pr)), 9)

    def test_legacy_project_keeps_approvals(self):
        root = Path(__file__).resolve().parents[1] / "examples/znakomy-golos"
        self.assertEqual(len(v.current(root)), 8)
        out = self.work / "legacy"
        v.build(root, out, True)
        self.assertNotIn("derivatives", v.read(out / "package.json"))
        self.assertEqual((out / "view.html").read_bytes(), (root / "preview/view.html").read_bytes())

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
