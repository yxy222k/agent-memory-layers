import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from test_capture_sync import Sandbox
from test_compatibility import cli


class ClientHooks(Sandbox):
    def setUp(self):
        super().setUp()
        self.home = self.repo.parent / "test home"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                        AML_HOME=str(self.home / "state"))
        self.config = self.home / ".codex" / "hooks.json"
        self.ag = self.home / ".gemini" / "config" / "hooks.json"

    def install(self, tool="codex", remove=False, *extra):
        params = [] if remove else ["--host", "fixture"]
        return cli("uninstall" if remove else "install", "--tool", tool, "--repo", self.repo,
                   *params, *extra, env=self.env)

    def bootstrap(self, fmt, **fields):
        data = dict(conversationId="session-A", **fields)
        result = cli("hook-start", "--repo", self.repo, "--host", "fixture", "--agent", fmt,
                     "--format", fmt, data=json.dumps(data), env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_codex_format(self):
        for _ in range(2):
            output = self.bootstrap("codex")["hookSpecificOutput"]
            self.assertEqual(output["hookEventName"], "SessionStart")
            self.assertIn("fixture/codex", output["additionalContext"])

    def test_claude_format(self):
        self.assertEqual(self.bootstrap("claude")["hookSpecificOutput"]["hookEventName"], "SessionStart")

    def test_antigravity_once(self):
        first = self.bootstrap("antigravity", invocationNum=0)
        self.assertIn("fixture/antigravity", first["injectSteps"][0]["ephemeralMessage"])
        self.assertEqual(self.bootstrap("antigravity"), {})
        markers = list((self.home / "state" / "state").iterdir())
        self.assertEqual(len(markers), 1)
        self.assertEqual(markers[0].read_bytes(), b"")
        self.assertNotIn("session-A", markers[0].name)

    def test_skip_later_calls(self):
        self.assertEqual(self.bootstrap("antigravity", invocationNum=1), {})
        self.assertIn("injectSteps", self.bootstrap("antigravity", invocationNum="0"))

    def test_idempotent(self):
        for tool, path in [("codex", self.config), ("antigravity", self.ag),
                           ("claude", self.home / ".claude" / "settings.json")]:
            self.assertEqual(self.install(tool).returncode, 0)
            before = path.read_bytes()
            self.assertEqual(self.install(tool).returncode, 0)
            self.assertEqual(before, path.read_bytes())
            self.assertEqual(before.count(b"hook-start"), 1)
            self.assertEqual(before.count(b"hook-stop"), 1)

    def test_mixed_group(self):
        self.assertEqual(self.install().returncode, 0)
        original = json.loads(self.config.read_text())
        unrelated = {"type": "command", "command": "echo aml.py hook-start"}
        original["hooks"]["SessionStart"][0]["hooks"].append(unrelated)
        original["custom"] = ["keep"]
        self.config.write_text(json.dumps(original))
        self.assertEqual(self.install("codex", True).returncode, 0)
        cfg = json.loads(self.config.read_text())
        self.assertEqual(cfg["hooks"]["SessionStart"][0]["hooks"], [unrelated])
        self.assertEqual(cfg["custom"], ["keep"])

    def test_reinstall_preserves_trust_slot(self):
        self.install()
        cfg = json.loads(self.config.read_text())
        start = cfg["hooks"]["SessionStart"][0]
        item = start["hooks"][0]
        item["command"] = item["command"].replace("--format codex", "--format claude")
        item["timeout"] = 77
        start["hooks"].append({"type": "command", "command": "other"})
        self.config.write_text(json.dumps(cfg))
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(json.loads(self.config.read_text()), cfg)

    def test_migrate_legacy_group(self):
        self.assertEqual(self.install("antigravity").returncode, 0)
        cfg = json.loads(self.ag.read_text()).pop("agent-memory-layers")
        old = {"hooks": {k: [{"matcher": "*", "hooks": hooks}] for k, hooks in cfg.items()},
               "third-party": {"keep": 1}}
        self.ag.write_text(json.dumps(old))
        self.assertEqual(self.install("antigravity").returncode, 0)
        self.assertEqual(self.ag.read_text().count("hook-start"), 1)
        self.assertIn("agent-memory-layers", json.loads(self.ag.read_text()))
        self.assertEqual(self.install("antigravity", True).returncode, 0)
        self.assertEqual(json.loads(self.ag.read_text()), {"third-party": {"keep": 1}})

    def test_instructions(self):
        self.policy(capture_policy={"work_only": True})
        dest = self.home / ".codex" / "AGENTS.md"
        dest.parent.mkdir()
        dest.write_text("Owner instructions\n")
        for _ in range(2):
            self.assertEqual(self.install().returncode, 0)
        text = dest.read_text()
        self.assertEqual(text.count("<!-- aml:begin -->"), 1)
        self.assertNotIn("--pull", text)
        self.assertIn("work findings only", text)
        self.assertEqual(self.install("codex", True).returncode, 0)
        self.assertEqual(dest.read_text(), "Owner instructions\n")

    def test_bad_config_not_replaced(self):
        self.config.parent.mkdir()
        self.config.write_text("{invalid")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(self.config.read_text(), "{invalid")
        self.assertFalse((self.config.parent / "AGENTS.md").exists())

    def test_instruction_only_targets(self):
        for tool in ["kimi", "gemini", "generic"]:
            target = self.home / (tool + ".md")
            self.assertEqual(self.install(tool, False, "--target", target).returncode, 0)
            self.assertTrue(target.exists())
            self.assertEqual(self.install(tool, True, "--target", target).returncode, 0)
            self.assertNotIn("aml:begin", target.read_text())

    def test_stop_from_installed_command(self):
        self.assertEqual(self.install().returncode, 0)
        cmd = json.loads(self.config.read_text())["hooks"]["Stop"][0]["hooks"][0]["command"]
        capture = self.call("capture", "--host", "fixture", "--agent", "codex", "--kind",
                            "inbox", "--body", "Probe", "--title", "Test")
        self.assertEqual(capture.returncode, 0)
        words = shlex.split(cmd) if os.name != "nt" else cmd
        result = subprocess.run(words, input="{}", text=True, capture_output=True, env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {})
        self.assertEqual(self.git("diff", "--name-only", "HEAD^", "HEAD"),
                         "inbox/" + Path(capture.stdout.strip()).name)

    def test_other_hook_directory(self):
        self.git("config", "core.hooksPath", "operator-hooks")
        self.assertEqual(self.install().returncode, 1)
        self.assertEqual(self.git("config", "--get", "core.hooksPath"), "operator-hooks")
        self.assertFalse(self.config.exists())

    def test_custom_pre_push(self):
        guard = self.repo / "scripts" / "git-hooks" / "pre-push"
        guard.write_text("# operator guard\n")
        self.assertEqual(self.install().returncode, 1)
        self.assertEqual(guard.read_text(), "# operator guard\n")
        self.assertFalse(self.config.exists())

    def test_prompt_migration(self):
        self.install()
        cfg = json.loads(self.config.read_text())
        cmd = cfg["hooks"]["Stop"][0]["hooks"][0]["command"].replace("hook-stop", "hook-prompt")
        other = {"type": "command", "command": "echo hook-prompt"}
        group = {"hooks": [{"type": "command", "command": cmd}, other]}
        cfg["hooks"]["UserPromptSubmit"] = [group]
        self.config.write_text(json.dumps(cfg))
        self.assertEqual(self.install().returncode, 0)
        actual = json.loads(self.config.read_text())["hooks"]["UserPromptSubmit"]
        self.assertEqual(actual, [{"hooks": [other]}])
