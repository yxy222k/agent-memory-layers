"""Use disposable local repositories. Never call a real client or remote."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "aml.py"
POLICY = dict(default="append_only", maintenance="explicit_user_approval", require_reviewed_diff=True,
              require_self_check=True, require_local_commit=True, owner_only=["0_control/rules.md"])
NOTE = "products/example-system/1_theory/example.md"


class Maintenance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        self.repo = self.tmp / "test instance"
        self.repo.mkdir()
        self.patch = self.tmp / "candidate.patch"
        self.env = dict(os.environ, HOME=str(self.tmp), GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="", GIT_AUTHOR_NAME="Test",
                        GIT_COMMITTER_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_EMAIL="test@example.invalid")
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.cli("init", self.repo, "--mode", "hub", "--local-only")
        self.config = self.repo / "aml.json"
        self.cfg = json.loads(self.config.read_text())
        self.cfg["write_policy"] = dict(POLICY)
        self.save()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env)

    def cli(self, *args, rc=0, data=""):
        result = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *map(str, args)],
                                input=data, capture_output=True, text=True, encoding="utf-8",
                                env=self.env, cwd=self.tmp)
        self.assertEqual(result.returncode, rc, result.stderr)
        return result.stdout if not rc else result.stderr

    def save(self):
        self.config.write_text(json.dumps(self.cfg))
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.base = self.git("rev-parse", "HEAD").decode().strip()

    def change(self, name=NOTE, text="---\nid: synthetic-note\n---\n# Observation\n", *, executable=False):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            path.unlink()
        else:
            path.write_text(text, encoding="utf-8")
        self.git("add", "--", name)
        if executable:
            self.git("update-index", "--chmod=+x", name)
        self.export()

    def export(self):
        self.patch.write_bytes(self.git("diff", "--cached", "--full-index", "--binary"))
        self.tree = self.git("write-tree").decode().strip()
        self.git("restore", "--staged", "--worktree", "--", ".")

    def dream(self, action, *args, rc=0):
        return self.cli("dream", action, "--repo", self.repo, "--patch", self.patch, *args, rc=rc)

    def review(self):
        data = json.loads(self.dream("review", "--json"))
        self.assertEqual(data["base"], self.base)
        self.assertEqual(data["sha256"], hashlib.sha256(self.patch.read_bytes()).hexdigest())
        self.assertEqual(data["candidate_tree"], self.tree)
        self.assert_clean()
        return data

    def approval(self):
        return ["--user-confirmed", "--base", self.base, "--approved-tree", self.tree,
                "--approved-sha256", hashlib.sha256(self.patch.read_bytes()).hexdigest()]

    def assert_clean(self):
        self.assertEqual(self.git("rev-parse", "HEAD").decode().strip(), self.base)
        self.assertFalse(self.git("status", "--porcelain"))

    def test_review_then_merge(self):
        self.change()
        self.assertEqual(self.review()["files"], [{"status": "A", "path": NOTE}])
        self.assertIn("candidate_tree=" + self.tree, self.dream("review"))
        result = json.loads(self.dream("merge", *self.approval(), "--json"))
        self.assertEqual(result["commit"], self.git("rev-parse", "HEAD").decode().strip())
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}").decode().strip(), self.tree)
        self.assertEqual(self.git("rev-parse", "HEAD^").decode().strip(), self.base)
        self.assertFalse(self.git("status", "--porcelain"))
        self.dream("merge", *self.approval(), rc=1)

    def test_edit_move_delete(self):
        self.git("mv", "inbox/README.md", "inbox/moved.md")
        self.change("0_control/INDEX.md", "# Index\n")
        self.assertEqual(sorted(c["status"] for c in self.review()["files"]), ["A", "D", "M"])
        self.dream("merge", *self.approval())
        self.assertFalse((self.repo / "inbox/README.md").exists())

    def test_standalone_custom_branch(self):
        shutil.rmtree(self.repo / "products")
        shutil.rmtree(self.repo / "0_control")
        shutil.rmtree(self.repo / "inbox")
        self.cli("init", self.repo, "--mode", "standalone", "--local-only")
        self.cfg.update(mode="standalone")
        self.cfg["write_policy"]["branch"] = "stable"
        self.git("branch", "-m", "stable")
        self.save()
        self.change("1_theory/test.md")
        self.review()
        self.dream("merge", *self.approval())

    def test_disabled_by_default(self):
        del self.cfg["write_policy"]
        self.save()
        self.change()
        self.dream("merge", *self.approval(), rc=1)
        self.assert_clean()

    def test_sync_forbidden(self):
        self.cfg["sync_policy"]["mode"] = "git_sync"
        self.save()
        self.change()
        self.dream("merge", *self.approval(), rc=1)
        self.assert_clean()

    def test_invalid_policy(self):
        for key, value in [("require_self_check", 1), ("require_reviewed_diff", False),
                           ("owner_only", []), ("auto_merge", True)]:
            self.cfg["write_policy"] = dict(POLICY, **{key: value})
            self.save()
            self.change()
            self.dream("review", rc=1)

    def test_extra_owner(self):
        self.cfg["write_policy"]["owner_only"] = ["0_control/rules.md", NOTE]
        self.save()
        self.change()
        self.dream("review", rc=1)

    def test_protected(self):
        for target in ["0_control/rules.md", "0_control/hosts/example/env.md", "scripts/aml.py",
                       "tests/test_guard.py", "aml.json", "inbox/AGENTS.md", "inbox/test.local.md",
                       "products/example-system/3_skills/example/SKILL.md", "inbox/.hidden.md",
                       "scripts/git-hooks/pre-push", "inbox/other.jsonl", "inbox/rUlEs.md"]:
            with self.subTest(target=target):
                self.change(target)
                self.dream("review", rc=1)
                self.assert_clean()

    def test_sensitive_binary(self):
        for body in ["ghp" + "_" + "x" * 35, "a\x00b"]:
            self.change(text=body)
            self.dream("review", rc=1)

    def test_executable(self):
        self.change(executable=True)
        self.dream("review", rc=1)

    @unittest.skipIf(os.name == "nt", "link privilege required")
    def test_link(self):
        (self.repo / NOTE).symlink_to(self.tmp / "outside")
        self.git("add", NOTE)
        self.export()
        self.dream("review", rc=1)
        self.assertFalse((self.tmp / "outside").exists())

    def test_path_traversal(self):
        self.change()
        self.patch.write_bytes(self.patch.read_bytes().replace(NOTE.encode(), b"../outside.md"))
        self.dream("review", rc=1)
        self.assertFalse((self.tmp / "outside.md").exists())

    def test_not_confirmed(self):
        self.change()
        self.review()
        args = self.approval()
        self.env["AML_USER_CONFIRMED"] = "1"
        for start, end in ((0, 1), (1, 3), (3, 5), (5, 7)):
            self.dream("merge", *args[:start], *args[end:], rc=1)
        self.assert_clean()

    def test_fingerprint(self):
        self.change()
        self.review()
        args = self.approval()
        self.patch.write_bytes(self.patch.read_bytes() + b"\n")
        self.dream("merge", *args, rc=1)
        self.assert_clean()

    def test_wrong_tree(self):
        self.change()
        self.tree = self.base
        self.dream("merge", *self.approval(), rc=1)
        self.assert_clean()

    def test_base_drift(self):
        self.change()
        args = self.approval()
        self.git("commit", "--allow-empty", "-qm", "advance")
        self.dream("merge", *args, rc=1)
        self.assertFalse(self.git("status", "--porcelain"))

    def test_other_branch(self):
        self.change()
        self.git("checkout", "-qb", "other")
        self.dream("review", rc=1)

    def test_dirty(self):
        self.change()
        extra = self.repo / "extra"
        extra.write_text("keep")
        self.dream("merge", *self.approval(), rc=1)
        self.git("add", "extra")
        self.dream("merge", *self.approval(), rc=1)
        self.assertEqual(extra.read_text(), "keep")
        self.assertFalse((self.repo / NOTE).exists())

    def test_override(self):
        self.change()
        self.env["GIT_INDEX_FILE"] = str(self.tmp / "other")
        self.dream("review", rc=1)

    def test_broken_link(self):
        self.change(text="---\nid: synthetic-note\n---\n[missing](unavailable.md)\n")
        self.assertIn("instance check failed", self.dream("review", rc=1))
        self.assert_clean()

    def test_missing_suite(self):
        self.cfg["write_policy"]["require_tests"] = True
        self.save()
        self.change()
        self.dream("review", rc=1)
        self.assert_clean()

    def instance_test(self, body):
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_instance.py").write_text(
            "import unittest\nfrom pathlib import Path\nclass Local(unittest.TestCase):\n"
            "    def test_content(self):\n        " + body + "\n")
        self.cfg["write_policy"]["require_tests"] = True
        self.save()
        self.change()

    def test_required_suite(self):
        self.instance_test(f"self.assertTrue(Path({NOTE!r}).exists())")
        self.review()
        self.dream("merge", *self.approval())

    def test_rollback(self):
        self.instance_test("self.assertFalse(Path('.git').exists())")
        self.review()
        self.assertIn("reverted only", self.dream("merge", *self.approval(), rc=1))
        self.assert_clean()

    def test_concurrent_edit(self):
        self.instance_test(f"if Path('.git').exists(): Path({NOTE!r}).write_text('keep'); self.fail()")
        self.assertIn("concurrent", self.dream("merge", *self.approval(), rc=1))
        self.assertEqual((self.repo / NOTE).read_text(), "keep")
        self.assertEqual(self.git("rev-parse", "HEAD").decode().strip(), self.base)

    def test_stop_has_no_merge_path(self):
        self.change()
        self.cli("hook-stop", "--repo", self.repo, "--host", "lab", "--agent", "test",
                 data=json.dumps({"action": "merge", "patch": str(self.patch), "user_confirmed": True}))
        self.assert_clean()

    def test_missing_route(self):
        self.change("products/example-system/MEMORY.md", None)
        self.assertIn("route", self.dream("review", rc=1))
        self.assert_clean()

    def test_ignored_target(self):
        (self.repo / ".git/info/exclude").write_text(NOTE + "\n")
        path = self.repo / NOTE
        path.write_text("---\nid: planned\n---\n")
        self.git("add", "-f", NOTE)
        self.export()
        path.write_text("keep")
        self.dream("merge", *self.approval(), rc=1)
        self.assertEqual(path.read_text(), "keep")

    def test_active_git_operation(self):
        self.change()
        (self.repo / ".git/MERGE_HEAD").write_text(self.base + "\n")
        self.dream("merge", *self.approval(), rc=1)

    def test_hooks_not_bypassed(self):
        hook = self.repo / "scripts/git-hooks/pre-commit"
        (self.repo / ".git/info/exclude").write_text("scripts/git-hooks/pre-commit\n")
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.change()
        self.assertIn("hooks", self.dream("merge", *self.approval(), rc=1))
        self.assert_clean()
