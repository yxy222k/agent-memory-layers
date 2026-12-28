"""Use only synthetic data. Upstream operations are replaced by test doubles."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_aml import aml
from test_compatibility import cli


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "instance"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.autocrlf", "false")
        result = cli("init", self.repo, "--mode", "hub", "--products", "alpha,beta", "--local-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True).strip()

    def policy(self, **fields):
        f = self.repo / "aml.json"
        cfg = json.loads(f.read_text())
        cfg.update(fields)
        f.write_text(json.dumps(cfg))

    def call(self, *args, data=""):
        return cli(*args, "--repo", self.repo, data=data)

    def capture(self, *extra, agent="demo", kind="inbox", data=""):
        return self.call("capture", "--host", "bench", "--agent", agent, "--title",
                         "Drift", "--kind", kind, *extra, data=data)

    def note(self, text="Field observation", **kwargs):
        r = self.capture("--body", text, **kwargs)
        self.assertEqual(r.returncode, 0, r.stderr)
        return Path(r.stdout.strip())

    def sync(self, *flags):
        return self.call("sync", "--host", "bench", "--agent", "demo", *flags)


class CaptureSync(Sandbox):
    def test_body_exact(self):
        r = self.capture("--body-stdin", data="line one\n\nline two\n")
        self.assertTrue(Path(r.stdout.strip()).read_text().endswith("line one\n\nline two\n"))

    def test_empty(self):
        self.assertNotEqual(self.capture("--body", " ").returncode, 0)
        self.assertNotEqual(self.capture("--body-stdin").returncode, 0)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_strict(self):
        self.policy(capture_policy={"require_body": True})
        self.assertEqual(self.capture().returncode, 1)

    def test_draft_skipped(self):
        path = Path(self.capture().stdout.strip())
        self.assertIn("draft: true", path.read_text())
        self.assertEqual(self.sync().returncode, 0)
        self.assertIn(path.name, self.git("ls-files", "--others"))

    def test_collision(self):
        dest = self.repo / "inbox" / "taken.md"
        dest.write_text("first")
        with self.assertRaises(FileExistsError):
            aml.publish_note(dest, "second")
        self.assertEqual(dest.read_text(), "first")

    def test_parallel(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            paths = list(pool.map(lambda _: self.note(), range(10)))
            statuses = list(pool.map(lambda _: self.sync().returncode, range(3)))
        self.assertEqual(len(set(paths)), 10)
        self.assertEqual(statuses, [0, 0, 0])
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), "2")

    def test_unrelated_index(self):
        staged = self.repo / "operator.md"
        staged.write_text("keep staged")
        self.git("add", "operator.md")
        staged.write_text("keep unstaged too")
        index = self.git("ls-files", "--stage", "operator.md")
        own = self.note()
        other = self.note(agent="other")
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(self.git("ls-files", "--stage", "operator.md"), index)
        self.assertEqual(staged.read_text(), "keep unstaged too")
        self.assertIn(other.name, self.git("ls-files", "--others"))
        self.assertEqual(self.git("diff", "--name-only", "HEAD^", "HEAD"), "inbox/" + own.name)

    def test_skip_edits_and_deletions(self):
        first, second = self.note(), self.note()
        self.assertEqual(self.sync().returncode, 0)
        old = self.git("rev-parse", "HEAD")
        first.write_text("edited")
        second.unlink()
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(self.git("rev-parse", "HEAD"), old)

    def test_retry(self):
        note = self.note()
        self.git("config", "user.name", "")
        with patch.dict(os.environ, {"GIT_AUTHOR_NAME": "", "GIT_COMMITTER_NAME": ""}):
            self.assertNotEqual(self.sync().returncode, 0)
        self.assertTrue(note.exists())
        self.git("config", "user.name", "Test")
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_partial_capture(self):
        note = self.note()
        self.git("add", str(note))
        note.write_text(note.read_text() + "changed")
        self.assertNotEqual(self.sync().returncode, 0)
        self.assertNotIn("changed", self.git("show", ":inbox/" + note.name))

    def test_sensitive(self):
        with patch.object(aml, "SECRET_PATTERNS", [("fixture", aml.re.compile("SIMULATED"))]):
            self.note("SIMULATED")
            self.assertEqual(aml.run_sync(self.repo, "bench", "demo")[0], 1)
            self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_unsafe_path(self):
        self.assertNotEqual(self.capture("--tenant", "../escape", "--body", "test").returncode, 0)

    def test_link(self):
        path = self.repo / "inbox"
        path.rename(self.repo / "old")
        try:
            path.symlink_to(self.repo.parent, target_is_directory=True)
        except OSError:
            self.skipTest("requires directory symlink support")
        self.assertEqual(self.capture("--body", "test").returncode, 1)

    def test_own_kinds(self):
        for kind in ("transcript", "anomaly"):
            self.assertEqual(self.capture("--product", "alpha", "--body", "evidence",
                                          kind=kind).returncode, 0)
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_local_stop(self):
        self.note()
        with patch.object(aml, "sync_upstream", side_effect=AssertionError("unexpected sync")):
            self.assertEqual(aml.run_sync(self.repo, "bench", "demo")[0], 0)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_local_start(self):
        with patch.object(aml, "git_cmd", side_effect=AssertionError("unexpected pull")):
            msg = aml.build_start_manifest(self.repo, "bench", "demo", do_pull=True)
            self.assertIn("Local only", msg)

    def test_local_pre_push(self):
        self.assertEqual(self.call("check-push").returncode, 1)

    def test_legacy_policy(self):
        f = self.repo / "aml.json"
        f.write_text('{"mode":"hub"}')
        with patch.object(aml, "sync_upstream", return_value=(0, "ok")) as upstream:
            aml.run_sync(self.repo, "bench", "demo")
            upstream.assert_called_once_with(self.repo)

    def test_explicit_git_sync(self):
        self.policy(sync_policy={"mode": "git_sync"})
        with patch.object(aml, "sync_upstream", return_value=(0, "ok")) as upstream:
            aml.run_sync(self.repo, "bench", "demo")
            upstream.assert_called_once()

    def test_no_push(self):
        self.policy(sync_policy={"mode": "git_sync"})
        with patch.object(aml, "sync_upstream") as upstream:
            aml.run_sync(self.repo, "bench", "demo", push=False)
            upstream.assert_not_called()

    def test_bad_policy(self):
        self.policy(sync_policy={"mode": "unknown"})
        for cmd in ["check-push", "sync", "start"]:
            self.assertNotEqual(self.call(cmd).returncode, 0)

    def test_invalid_json(self):
        (self.repo / "aml.json").write_text("{")
        self.assertNotEqual(self.call("check-push").returncode, 0)

    def test_git_retry(self):
        answers = [(0, "ref"), (0, "1"), (1, ""), (0, ""), (0, "")]
        with patch.object(aml, "git_cmd", side_effect=answers) as git, patch.object(aml.time, "sleep"):
            self.assertEqual(aml.sync_upstream(self.repo)[0], 0)
        self.assertEqual([c.args[1] for c in git.call_args_list],
                         ["rev-parse", "rev-list", "push", "pull", "push"])

    def test_no_override(self):
        self.policy(sync_policy={"mode": "git_sync"})
        self.assertEqual(cli("init", self.repo, "--mode", "hub", "--local-only").returncode, 1)
        self.assertFalse(aml.local_only(aml.load_config(self.repo)))

    def test_lock_guard(self):
        with patch.object(aml, "is_gitcrypt_locked", return_value=True), patch.object(aml, "sync_upstream") as remote:
            self.assertIn("skipped", aml.run_sync(self.repo, "bench", "demo")[1])
            remote.assert_not_called()
