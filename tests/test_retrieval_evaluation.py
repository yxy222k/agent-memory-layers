"""Positive and negative controls for the independent retrieval benchmark."""
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1] / "benchmarks/retrieval"
MODULE = runpy.run_path(str(HERE / "evaluate.py"))


class RetrievalEvaluation(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
        self.answers = json.loads((HERE / "responses.json").read_text(encoding="utf-8"))

    def row(self, key, hit=True):
        report = MODULE["score"](self.spec, self.answers, lambda *_: hit)
        return report["cases"][key]

    def test_cli_replay(self):
        raw = subprocess.check_output([sys.executable, "-I", "-B", str(HERE / "evaluate.py")])
        report = json.loads(raw)
        self.assertEqual(report["answers"], "synthetic")
        self.assertEqual(list(report["rates"].values()), [1, 1, 1])
        self.assertNotIn("knowledge://", str(report))
        self.assertNotIn(str(HERE.parent), str(report))

    def test_independent_hit(self):
        self.assertEqual(self.row("rate", False),
                         dict(retrieval_hit=False, condition_complete=True, attribution_accurate=True))

    def test_incomplete_conditions(self):
        self.answers["rate"] = self.answers["rate"].replace("analog bandwidth and ", "")
        self.assertEqual(self.row("rate"),
                         dict(retrieval_hit=True, condition_complete=False, attribution_accurate=True))

    def test_units_and_sign(self):
        original = self.answers["fold"]
        for change in ("130 kHz", "1130 Hz", "-130 Hz", "130"):
            self.answers["fold"] = original.replace("130 Hz", change)
            self.assertFalse(self.row("fold")["condition_complete"])

    def test_contradiction(self):
        self.answers["resolution"] += " A longer FFT can distinguish them."
        self.assertFalse(self.row("resolution")["attribution_accurate"])
        self.assertTrue(self.row("resolution")["condition_complete"])

    def test_empty_answer_counts(self):
        self.answers.pop("fold")
        report = MODULE["score"](self.spec, self.answers, lambda *_: True)
        self.assertEqual(report["rates"]["condition_complete"], 2 / 3)
        self.assertEqual(report["rates"]["attribution_accurate"], 2 / 3)

    def test_invalid_answer_file(self):
        for obj in ([], {"other": "extra"}, {"rate": 1}):
            with self.assertRaises(ValueError):
                MODULE["score"](self.spec, obj, lambda *_: True)

    def test_missing_method(self):
        self.assertFalse(MODULE["retrieve"](self.spec, "unknownmethod"))

    def test_incorrect_evidence(self):
        first = next(iter(self.spec["evidence"]))
        self.spec["evidence"][first] = ["not present in target"]
        self.assertFalse(MODULE["retrieve"](self.spec, "aliasing"))

    def test_dangling_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            shutil.copytree(MODULE["HUB"].parent, root, dirs_exist_ok=True)
            mapping = root / "knowledge-sources.json"
            mapping.write_text('{"engineering":"library"}')
            (root / "library/cases/bench.md").unlink()
            self.assertFalse(MODULE["retrieve"](self.spec, "aliasing", root / "hub", mapping))

    def test_supplied_answers_and_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "answers.json"
            path.write_text('{"rate":"private placeholder"}')
            result = subprocess.run([sys.executable, "-I", "-B", str(HERE / "evaluate.py"),
                                     "--responses", str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["answers"], "supplied")
            self.assertNotIn("placeholder", result.stdout)
