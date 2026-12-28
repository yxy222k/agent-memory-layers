from pathlib import Path

from test_capture_sync import Sandbox, aml


class ScopeIsolation(Sandbox):
    def setUp(self):
        super().setUp()
        self.product = self.repo / "products" / "alpha"
        for tenant in ("red", "blue"):
            (self.product / "tenants" / tenant).mkdir()
        self.red = ["--product", "alpha", "--tenant", "red"]
        self.blue = ["--product", "alpha", "--tenant", "blue"]

    def test_tenant_across_layers(self):
        for kind in ("inbox", "anomaly", "transcript"):
            r = self.capture(*self.red, "--body", "RestrictedMarker", kind=kind)
            self.assertEqual(r.returncode, 0, r.stderr)
        for scope in [[], self.blue, ["--product", "alpha"], ["--product", "beta"]]:
            self.assertEqual(self.call("search", *scope, "RestrictedMarker").returncode, 1)
        self.assertEqual(self.call("search", *self.red, "RestrictedMarker").stdout.count("RestrictedMarker"), 3)

    def test_unknown_tenant(self):
        self.assertEqual(self.call("search", "--product", "alpha", "--tenant", "other", ".*").stdout, "")

    def test_missing_product(self):
        self.assertNotEqual(self.call("search", "--tenant", "red", ".*").returncode, 0)

    def test_traversal(self):
        for name in ["..", ".", "../alpha", "a/b"]:
            self.assertNotEqual(self.call("search", "--product", name, ".*").returncode, 0)

    def test_new_tenant_transcript(self):
        r = self.capture("--product", "alpha", "--tenant", "green", "--body", "init", kind="transcript")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(Path(r.stdout.strip()).parent.parent.name, "green")

    def test_cross_tenant_event(self):
        r = self.capture(*self.red, "--body", "private")
        key = aml.parse_frontmatter(Path(r.stdout.strip()).read_text())["id"]
        self.assertNotEqual(self.capture(*self.blue, "--body", "errata", "--corrects", key).returncode, 0)

    def test_cross_product(self):
        self.capture("--product", "beta", "--body", "OtherProject")
        self.assertEqual(self.call("search", "--product", "alpha", "OtherProject").returncode, 1)

    def test_control_map(self):
        (self.repo / "0_control" / "INDEX.md").write_text("OtherProject")
        self.assertEqual(self.call("search", "--product", "alpha", "OtherProject").returncode, 1)

    def test_archive(self):
        self.policy(archived_inbox_products=["retired"])
        p = self.repo / "inbox" / "previous.md"
        p.write_text("---\nproduct_hint: retired\n---\nArchiveSignal\n")
        self.assertIn("ArchiveSignal", self.call("search", "--product", "retired", "ArchiveSignal").stdout)
        self.assertEqual(self.capture("--product", "retired", "--body", "new").returncode, 1)

    def test_archive_does_not_shadow(self):
        self.policy(archived_inbox_products=["alpha"])
        (self.product / "MEMORY.md").write_text("ExistingRoute")
        self.assertIn("ExistingRoute", self.call("search", "--product", "alpha", "ExistingRoute").stdout)

    def test_link(self):
        f = self.product / "tenants" / "red" / "sample.md"
        f.write_text("RestrictedMarker")
        try:
            (self.product / "1_theory" / "link.md").symlink_to(f)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.call("search", "--product", "alpha", "RestrictedMarker").returncode, 1)

    def test_local_and_hidden(self):
        for name in ["note.local.md", ".hidden.md", ".env"]:
            (self.product / "1_theory" / name).write_text("RestrictedMarker")
        self.assertEqual(self.call("search", "RestrictedMarker").returncode, 1)
