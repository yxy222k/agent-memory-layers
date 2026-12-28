"""Public v3 CLI contracts. All fixtures use the distributed demo or temporary files."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

KIT = Path(__file__).resolve().parents[1]
SCRIPT = KIT / "scripts" / "aml.py"
DEMO = KIT / "examples" / "precision-stage-hub"


def cli(*args, data="", env=None):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)],
                          input=data, capture_output=True, text=True, encoding="utf-8", env=env)


class Compatibility(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "test instance"

    def test_commands(self):
        help_text = cli("--help").stdout
        for name in ("start", "init", "install", "uninstall", "hook-start", "hook-stop",
                     "capture", "sync", "search", "dream", "check", "check-push", "eval"):
            self.assertIn(name, help_text)

    def test_dream_actions(self):
        text = cli("dream", "--help").stdout
        for action in ["triage", "start", "diff", "stats", "clean"]:
            self.assertIn(action, text)

    def test_install_targets(self):
        for op in ["install", "uninstall"]:
            text = cli(op, "--help").stdout
            for tool in ["claude", "antigravity", "codex", "gemini", "kimi", "generic"]:
                self.assertIn(tool, text)

    def test_no_clobber(self):
        self.root.mkdir()
        path = self.root / "aml.json"
        path.write_text('{"mode":"hub","custom":true}')
        self.assertEqual(cli("init", self.root, "--mode", "hub").returncode, 0)
        self.assertEqual(path.read_text(), '{"mode":"hub","custom":true}')

    def test_title_only_templates(self):
        self.assertEqual(cli("init", self.root, "--mode", "standalone").returncode, 0)
        for kind in ["inbox", "transcript", "anomaly"]:
            result = cli("capture", "--repo", self.root, "--kind", kind, "--title", "Example")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Example", Path(result.stdout.strip()).read_text())

    def test_search_backends(self):
        for flags, expected in [([], 1), (["--tenant", "site-east"], 0)]:
            args = ["search", "--repo", DEMO, "--product", "motion-stage", *flags, "0.30"]
            fallback = cli(*args, env=dict(os.environ, PATH=""))
            self.assertEqual(fallback.returncode, expected)
            if shutil.which("rg"):
                actual = cli(*args)
                self.assertEqual(actual.returncode, expected)
                self.assertEqual(sorted(actual.stdout.splitlines()), sorted(fallback.stdout.splitlines()))

    def test_search_no_match(self):
        result = cli("search", "--repo", DEMO, "not_a_known_phrase_92018")
        self.assertEqual((result.returncode, result.stdout), (1, ""))

    def test_start_manifest(self):
        text = cli("start", "--repo", DEMO, "--host", "bench-01", "--agent", "demo").stdout
        self.assertIn("READ-ON-START", text)
        self.assertIn("READ-ON-DEMAND", text)

    def test_eval_json(self):
        root = DEMO / "products" / "motion-stage" / "eval"
        out = self.root / "scores.json"
        result = cli("eval", "--cases", root / "cases.jsonl", "--responses",
                     root / "sample_ablation_responses.jsonl", "--json-out", out)
        self.assertEqual(result.returncode, 0, result.stderr)
        arms = json.loads(out.read_text())["arms"]
        self.assertEqual((arms["A0"]["pass_count"], arms["C"]["pass_count"]), (0, 5))

    def test_cli_parse_error(self):
        self.assertEqual(cli("capture", "--kind", "unknown").returncode, 2)
