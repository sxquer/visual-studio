"""Изолированные проверки досье, предложений пары и выбора драматурга."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import materials, visual


class MaterialsTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        visual.save(self.root / "stages.json", dict(workflow=2, accepted=[]))
        story = self.root / "story.json"
        visual.save(story, dict(
            title="Письмо", revision="1",
            scenes=[dict(scene_id="B1", line_ids=["R9", "R2"])],
            lines=[dict(line_id="R9", scene_id="B1", text="— Где письмо?"),
                   dict(line_id="R2", scene_id="B1", text="Оно вернулось.")]))
        self.source = dict(id="E1", title="Конверт", url="https://example.org/1",
                           locator="Оборот", supports="Штамп", limits="Дата стёрта",
                           rights="reference_only", status="verified")
        self.reviews = [
            dict(role="documents", sources=["E1"], finding="Есть штамп", gap="Нет даты"),
            dict(role="objects", sources=[], finding="Нет оригинала", gap="Размер"),
            dict(role="witnesses", sources=[], finding="Нет показаний", gap="Адресат")]
        self.evidence = dict(revision="1", story_sha256=hashlib.sha256(story.read_bytes()).hexdigest(),
                             sources=[self.source], reviews=self.reviews)
        self.thread = dict(id="C1", setup="R9", payoff="R2", sources=["E1"], need="Ответ",
                           shift="Возврат", gesture="Перевернуть", risk="Выдать штамп")
        self.idea = dict(id="D1", thread="C1", title="Оборот", start="R9", reveal="R2",
                         kind="broll", mode="reconstruction", sources=["E1"], basis="Штамп",
                         limit="Макет", before="Адрес", action="Поворот", after="Штамп",
                         gain="Отказ", method="Макро", assets="Конверт", fallback="Схема",
                         test="Кому вернули письмо?")
        self.ideas = [self.idea]
        self.decisions = [dict(idea="D1", verdict="try", reason="Виден отказ")]

    def check(self):
        visual.save(self.root / "evidence.json", self.evidence)
        path = self.root / "derivatives.json"
        visual.save(path, dict(ideas=self.ideas))
        # Каждая правка уже прочитана. Устаревшая сумма не должна скрыть ошибку данных.
        visual.save(self.root / "resonance.json", dict(
            threads=[self.thread], decisions=self.decisions,
            reviewed_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        visual.load(self.root, 2)

    def test_three_distinct_archive_roles_and_full_coverage(self):
        witness = self.reviews.pop()
        with self.assertRaisesRegex(ValueError, "три отчёта"):
            self.check()
        self.reviews.append(dict(witness, role="objects"))
        with self.assertRaisesRegex(ValueError, "направления поиска"):
            self.check()
        self.reviews[-1] = witness
        self.reviews[0]["sources"] = []
        with self.assertRaisesRegex(ValueError, "вне отчётов"):
            self.check()

    def test_references_must_be_known_and_unique_in_each_file(self):
        for row in (self.reviews[0], self.thread, self.idea):
            for bad in (["E9"], ["E1", "E1"], "E1"):
                with self.subTest(row=row.get("id", "documents"), sources=bad):
                    row["sources"] = bad
                    with self.assertRaisesRegex(ValueError, "ссылки E"):
                        self.check()
            row["sources"] = ["E1"]

    def test_permission_and_factual_support_are_independent(self):
        self.check()  # Можно опереться на факт без права воспроизведения оригинала.
        self.source["rights"] = "cleared"
        with self.assertRaisesRegex(ValueError, "permission"):
            self.check()
        self.source["permission"] = "Разрешение владельца конверта"
        self.check()
        lead = dict(self.source, id="E2", title="Черновик", status="lead")
        self.evidence["sources"].append(lead)
        self.reviews[0]["sources"].append("E2")
        self.check()  # В досье может оставаться непроверенный материал.
        self.idea["sources"].append("E2")
        with self.assertRaisesRegex(ValueError, "непроверенный факт"):
            self.check()

    def test_only_fiction_can_omit_sources(self):
        self.idea["sources"] = []
        for mode in ("observation", "diagram", "reconstruction"):
            self.idea["mode"] = mode
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "фактической опоры"):
                self.check()
        self.idea["mode"] = "fiction"
        self.check()

    def test_story_order_overrides_line_numbers_for_both_spans(self):
        self.check()  # В тексте R9 стоит раньше R2.
        for row, first, last in ((self.thread, "setup", "payoff"), (self.idea, "start", "reveal")):
            with self.subTest(span=first):
                row[first], row[last] = "R2", "R9"
                with self.assertRaisesRegex(ValueError, row["id"] + ".*порядок строк"):
                    self.check()
                row[last] = "R2"
                self.check()  # Допустимо действие в одной строке.
                row[first] = "R9"

    def test_unknown_thread(self):
        self.idea["thread"] = "C2"
        with self.assertRaisesRegex(ValueError, "неизвестная связь C"):
            self.check()

    def test_each_idea_needs_its_own_completed_review(self):
        self.ideas.append(dict(self.idea, id="D2", kind="animation"))
        with self.assertRaisesRegex(ValueError, "отдельный ответ"):
            self.check()
        self.decisions.append(dict(idea="D2", verdict="revise", reason="Не виден штамп"))
        with self.assertRaisesRegex(ValueError, "D2.*незавершённая"):
            self.check()
        self.decisions[-1].update(verdict="cut", reason=" ")
        with self.assertRaisesRegex(ValueError, "D2.*reason"):
            self.check()
        self.decisions[-1]["reason"] = "Дублирует поворот"
        self.check()

    def test_type_requires_lettering_and_static_alternative(self):
        self.idea["kind"] = "type"
        with self.assertRaisesRegex(ValueError, "D1"):
            self.check()
        lettering = dict(text=["Возврат"], purpose="evidence", loss="Причина возврата",
                         operation="Снять маску", static="Оборот конверта")
        self.idea["lettering"] = lettering
        self.check()
        for key in ("loss", "operation", "static"):
            self.idea["lettering"] = {**lettering, key: " "}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                self.check()

    def test_quotes_need_justified_exception_even_outside_type(self):
        for kind, text in (("type", ["Адрес", "ГДЕ   письмо!"]), ("broll", ["Где", "ПИСЬМО"])):
            with self.subTest(kind=kind, text=text):
                lettering = dict(text=text, purpose="prop", loss="Положение слов",
                                 operation="Сравнить", static="Две строки рядом")
                self.idea.update(kind=kind, lettering=lettering)
                with self.assertRaisesRegex(ValueError, "повторение реплики"):
                    self.check()
                lettering.update(purpose="exception", why_cc_insufficient="  ")
                with self.assertRaisesRegex(ValueError, "why_cc_insufficient"):
                    self.check()
                lettering["why_cc_insufficient"] = "Нужна привязка слов к штампу"
                self.check()

    def test_dramaturg_must_respect_review_and_explain_rejections(self):
        pair = dict(resonance=dict(decisions=self.decisions))
        beat = dict(id="B1", materials=["D1"])
        self.decisions[0]["verdict"] = "cut"
        with self.assertRaisesRegex(ValueError, "исключено"):
            materials.check_choices([beat], pair)
        self.decisions[0]["verdict"] = "reserve"
        with self.assertRaisesRegex(ValueError, "условие"):
            materials.check_choices([beat], pair)
        beat["conditions"] = {"D1": "Если читается штамп"}
        materials.check_choices([beat], pair)
        beat["rejected"] = [dict(idea="D1", reason="Штамп размыт")]
        with self.assertRaisesRegex(ValueError, "отказ"):
            materials.check_choices([beat], pair)
        beat["materials"] = []
        beat["rejected"][0]["reason"] = ""
        with self.assertRaisesRegex(ValueError, "reason"):
            materials.check_choices([beat], pair)
