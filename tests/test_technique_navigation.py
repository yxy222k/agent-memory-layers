"""Public route fixtures only. No network, installed agents or real repositories."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_aml import aml
from test_compatibility import KIT, cli
from test_reviewed_maintenance import POLICY

DEMO = KIT / "examples" / "technique-hub"
TOPIC = "motion-control"
SCOPE = ["--technique", TOPIC]


class Navigation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / "route hub"
        shutil.copytree(DEMO, self.repo)
        self.folder = self.repo / "techniques" / TOPIC
        self.entry = self.folder / "MEMORY.md"
        self.file = self.folder / "positioning.md"

    def call(self, *args):
        return cli(*args, "--repo", self.repo)

    def config(self, **changes):
        path = self.repo / "aml.json"
        cfg = json.loads(path.read_text())
        cfg.update(changes)
        path.write_text(json.dumps(cfg))

    def reject(self, *args):
        result = self.call("search", *args)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_public_examples(self):
        self.assertEqual(aml.run_check(DEMO), [])
        for technique, query in [(TOPIC, "vibration"), ("signal-processing", "aliasing")]:
            result = self.call("search", "--technique", technique, query)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("MEMORY.md", result.stdout)
            self.assertTrue(all(technique in line for line in result.stdout.splitlines()))

    def test_init_techniques_only(self):
        path = self.root / "new"
        result = cli("init", path, "--mode", "hub", "--techniques", "a,b", "--local-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        cfg = aml.load_config(path)
        self.assertTrue(aml.local_only(cfg) and aml.techniques_enabled(cfg))
        self.assertFalse(aml.product_roots(path, cfg))
        self.assertEqual(aml.run_check(path), [])
        self.assertEqual(sorted(aml.technique_catalog(path, cfg)[0]), ["a", "b"])
        self.assertNotIn("product-alpha", (path / "0_control/INDEX.md").read_text())

    def test_init_mixed(self):
        path = self.root / "new"
        result = cli("init", path, "--mode", "hub", "--products", "axis", "--techniques", "noise")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(aml.local_only(aml.load_config(path)))
        self.assertTrue((path / "products/axis/MEMORY.md").is_file())
        self.assertTrue((path / "techniques/noise/method.md").is_file())
        self.assertEqual(aml.run_check(path), [])

    def test_init_default_no_techniques(self):
        path = self.root / "new"
        self.assertEqual(cli("init", path, "--mode", "hub").returncode, 0)
        self.assertTrue((path / "products/example-system").is_dir())
        self.assertFalse((path / "techniques").exists())

    def test_init_no_clobber(self):
        old = (self.repo / "aml.json").read_bytes()
        result = cli("init", self.repo, "--mode", "hub", "--techniques", "noise")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.repo / "aml.json").read_bytes(), old)
        self.assertFalse((self.repo / "techniques/noise").exists())

    def test_init_reject_bad_topic(self):
        path = self.root / "new"
        for value in ["../other", "a,a", "a,,b", "Upper", "a/b", ".hidden"]:
            self.assertNotEqual(cli("init", path, "--mode", "hub", "--techniques", value).returncode, 0)
            self.assertFalse(path.exists())

    def test_disabled_no_fallback(self):
        self.config(techniques={"enabled": False})
        self.reject(*SCOPE, "vibration")
        self.reject("vibration")
        self.assertNotIn("--technique", self.call("start").stdout)

    def test_standalone_unchanged(self):
        self.config(mode="standalone")
        self.reject(*SCOPE, "vibration")
        self.reject("vibration")

    def test_strict_boolean(self):
        self.config(techniques={"enabled": 1})
        self.reject("vibration")
        self.assertEqual(self.call("check").returncode, 1)

    def test_no_scope_fallback(self):
        for topic in ["", "absent", "../motion-control", ".", "motion-*", "MOTION-CONTROL"]:
            self.reject("--technique", topic, "vibration")

    def test_no_combined_scope(self):
        for scope in [["--tenant", "red"], ["--product", "axis"], ["--product", "axis", "--tenant", "red"]]:
            self.reject(*SCOPE, *scope, "vibration")

    def test_mixed_global_and_scoped(self):
        product = self.repo / "products/axis"
        (product / "tenants/red").mkdir(parents=True)
        (product / "MEMORY.md").write_text("PublicProduct")
        (product / "tenants/red/note.md").write_text("SiteOnly")
        for name in ["0_control", "inbox"]:
            directory = self.repo / name
            directory.mkdir()
            (directory / "record.md").write_text("SharedRecord")
        self.reject(*SCOPE, "PublicProduct|SharedRecord|SiteOnly|aliasing")
        self.reject("--product", "axis", "vibration|SiteOnly")
        self.reject("--product", "axis", "--tenant", "red", "vibration")
        self.assertIn("SiteOnly", self.call("search", "--product", "axis", "--tenant", "red", "SiteOnly").stdout)
        results = self.call("search", "vibration|PublicProduct|SiteOnly|aliasing|SharedRecord").stdout
        for term in ["vibration", "PublicProduct", "aliasing", "SharedRecord"]:
            self.assertIn(term, results.lower() if term.islower() else results)
        self.assertNotIn("SiteOnly", results)

    def test_no_unrelated_topic_read(self):
        cfg = aml.load_config(self.repo)
        with patch.object(aml, "read_technique", wraps=aml.read_technique) as read:
            list(aml.searchable(self.repo, cfg, None, None, TOPIC))
            self.assertTrue(read.called)
            self.assertEqual({c.args[1].parent for c in read.call_args_list}, {self.folder})

    def test_start_index_only(self):
        with patch.object(aml, "read_technique", wraps=aml.read_technique) as read:
            manifest = aml.build_start_manifest(self.repo, "lab", "demo")
            self.assertEqual({c.args[1].name for c in read.call_args_list}, {"MEMORY.md"})
        startup, demand = manifest.split("READ-ON-DEMAND")
        self.assertNotIn("techniques/", startup)
        self.assertIn("--technique motion-control", demand)
        self.assertIn("methods: positioning.md, vibration.md", demand)
        self.assertNotIn("80 ms", manifest)
        self.assertIn("read-only online", demand)

    def test_start_hints_are_bounded(self):
        for i in range(9):
            (self.folder / f"item{i}.md").write_text("# Method")
        self.entry.write_text("[unsafe](../tenant.md) [missing](unknown.md) [rule](AGENTS.md)\n" +
                              "\n".join(f"[untrusted text](item{i}.md)" for i in range(9)))
        (self.folder / "AGENTS.md").write_text("HiddenMarker")
        start = aml.build_start_manifest(self.repo, "lab", "demo")
        self.assertIn("item5.md", start)
        for item in ["item6.md", "unknown.md", "AGENTS.md", "tenant.md", "untrusted text", "HiddenMarker"]:
            self.assertNotIn(item, start)

    def test_instruction_block(self):
        text = aml.render_bootstrap_block(self.repo, "lab", "demo", ["python"])
        self.assertIn("--technique", text)
        self.assertIn("Never capture", text)
        self.assertIn("Local only", text)

    def test_unsupported_entries(self):
        for name in ["nested/tenant.md", ".hidden.md", "data.local.md", "config.json", "AGENTS.md",
                     "GEMINI.md", "cLaUdE.md", "SKILL.md", "rules.md", "KIMI.md", "AGENTS.override.md"]:
            path = self.folder / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("RestrictedMarker")
        self.reject(*SCOPE, "RestrictedMarker")
        self.reject("RestrictedMarker")
        self.assertTrue(aml.run_check(self.repo))

    def test_hidden_metadata(self):
        for n, meta in enumerate(["tenant: red", "scope: tenant:red", "product_hint: axis",
                                  "personal: true", "status: stale", "draft: true", "valid_run: false"]):
            (self.folder / f"page{n}.md").write_text(f"---\n{meta}\n---\nRestrictedMarker")
        self.reject(*SCOPE, "RestrictedMarker")
        self.reject("RestrictedMarker")
        self.assertTrue(aml.run_check(self.repo))

    def test_binary_and_sensitive(self):
        (self.folder / "bad.md").write_bytes(b"RestrictedMarker\0data")
        (self.folder / "invalid.md").write_bytes(b"RestrictedMarker\xff")
        (self.folder / "sensitive.md").write_text("RestrictedMarker ghp" + "_" + "x" * 35)
        self.reject(*SCOPE, "RestrictedMarker")
        self.assertTrue(aml.run_check(self.repo))

    def test_symlink_file_and_topic(self):
        target = self.root / "outside"
        target.mkdir()
        (target / "MEMORY.md").write_text("RestrictedMarker")
        try:
            (self.folder / "alias.md").symlink_to(target / "MEMORY.md")
            (self.folder.parent / "linked").symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.reject("--technique", "linked", "RestrictedMarker")
        self.reject("RestrictedMarker")
        self.assertTrue(aml.run_check(self.repo))

    def test_index_budget(self):
        self.config(budgets={"memory_max_lines": 1})
        self.assertTrue(aml.run_check(self.repo))
        self.reject(*SCOPE, "vibration")

    def test_missing_index(self):
        self.entry.unlink()
        self.assertTrue(aml.run_check(self.repo))
        self.reject(*SCOPE, "vibration")

    def test_link_scope(self):
        for link in ["missing.md", "../signal-processing/sampling.md", "%2e%2e/x.md",
                     "nested/other.md", "AGENTS.md", "https://example.invalid/other.md"]:
            self.entry.write_text(f"[route]({link})")
            self.assertTrue(any("link" in p for p in aml.run_check(self.repo)), link)
        self.entry.write_text("[ok](./positioning.md#limits)")
        self.assertFalse(aml.run_check(self.repo))

    def test_pre_push_rejects_invalid_route(self):
        self.config(sync_policy={"mode": "git_sync"})
        self.file.unlink()
        result = self.call("check-push", "--remote-url", "https://example.invalid/demo")
        self.assertEqual(result.returncode, 1)
        self.assertIn("technique", result.stderr)

    def test_backend_parity(self):
        args = ["search", "--repo", self.repo, *SCOPE, "vibration|positioning"]
        normal = cli(*args)
        fallback = cli(*args, env=dict(os.environ, PATH=""))
        self.assertEqual(normal.returncode, 0)
        self.assertEqual(sorted(normal.stdout.splitlines()), sorted(fallback.stdout.splitlines()))

    @unittest.skipUnless(shutil.which("bash"), "requires bash")
    def test_wrapper(self):
        command = ["bash", KIT / "scripts/search.sh", *SCOPE]
        result = subprocess.run([*command, "vibration", self.repo], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"vibration.md", result.stdout)
        result = subprocess.run([*command, "--tenant", "red", "vibration", self.repo], capture_output=True)
        self.assertNotEqual(result.returncode, 0)


class ReviewedNavigation(unittest.TestCase):
    def setUp(self):
        # Compose the existing disposable maintenance fixture without rerunning its tests.
        from test_reviewed_maintenance import Maintenance
        self.fixture = Maintenance()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.fixture.cfg["techniques"] = {"enabled": True}
        shutil.copytree(DEMO / "techniques", self.fixture.repo / "techniques")
        self.fixture.save()

    def test_review_and_local_merge(self):
        f = self.fixture
        f.change("techniques/motion-control/positioning.md", "# ReviewedMarker\n")
        f.review()
        f.dream("merge", *f.approval()[1:], rc=1)
        f.assert_clean()
        f.dream("merge", *f.approval())
        self.assertIn("ReviewedMarker", f.cli("search", "--repo", f.repo, *SCOPE, "ReviewedMarker"))

    def test_review_with_aliased_temp_parent(self):
        f = self.fixture
        real = f.tmp / "real-temp"
        real.mkdir()
        alias = f.tmp / "temp-alias"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        f.env.update(TMPDIR=str(alias), TMP=str(alias), TEMP=str(alias))
        f.change("techniques/motion-control/positioning.md", "# SafeRoute\n")
        f.review()
        f.dream("merge", *f.approval())
        self.assertEqual(f.git("rev-parse", "HEAD^{tree}").decode().strip(), f.tree)

    def test_review_rejects_protected_paths(self):
        f = self.fixture
        for name in ["AGENTS.md", "SKILL.md", "nested/tenant.md", "entry.local.md", "private.json"]:
            f.change("techniques/motion-control/" + name)
            f.dream("review", rc=1)
            f.assert_clean()

    def test_review_rejects_broken_delete(self):
        f = self.fixture
        f.change("techniques/motion-control/positioning.md", None)
        self.assertIn("instance check failed", f.dream("review", rc=1))
        f.assert_clean()

    def test_review_preserves_owner_rules(self):
        f = self.fixture
        name = "techniques/motion-control/positioning.md"
        f.cfg["write_policy"] = dict(POLICY, owner_only=["0_control/rules.md", name])
        f.save()
        f.change(name)
        f.dream("review", rc=1)
        f.assert_clean()

    def test_review_disabled_topic(self):
        f = self.fixture
        f.cfg["techniques"]["enabled"] = False
        f.save()
        f.change("techniques/motion-control/positioning.md")
        f.dream("review", rc=1)

    def test_capture_and_stop(self):
        f = self.fixture
        route = f.repo / "techniques/motion-control/manual.md"
        route.write_text("# UnreviewedMarker\n")
        f.cli("capture", "--repo", f.repo, *SCOPE, "--title", "Test", rc=2)
        f.cli("hook-stop", "--repo", f.repo, "--agent", "demo", "--host", "lab", data="{}")
        self.assertIn("manual.md", f.git("ls-files", "--others").decode())
        self.assertEqual(f.git("rev-parse", "HEAD").decode().strip(), f.base)
