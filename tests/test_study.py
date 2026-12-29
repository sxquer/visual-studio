"""Согласованность автономной тетради с повторной проверкой пилота."""
import runpy
import unittest
from pathlib import Path

from tools import visual


class StudyTest(unittest.TestCase):
    def test_case_uses_current_decisions_and_same_text(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        root = examples / "znakomy-golos-2"
        self.assertEqual((root / "story.json").read_bytes(), (examples / "znakomy-golos/story.json").read_bytes())
        path, regenerated = runpy.run_path(str(root / "sync_study.py"))["update"]()
        self.assertEqual(path.read_text(encoding="utf8"), regenerated)
        self.assertEqual(len(visual.current(root)), visual.stage_number(visual.pipeline(root), "2.3"))
        self.assertEqual({d["kind"] for d in visual.read(root / "derivatives.json")["ideas"]},
                         {"broll", "model", "animation", "type"})
        decisions = {d["idea"]: d["verdict"] for d in visual.read(root / "resonance.json")["decisions"]}
        for case in visual.read(root / "revision.json")["returned"]:
            self.assertEqual(case["review"]["verdict"], "revise")
            self.assertEqual(decisions[case["proposal"]["id"]], "try")
