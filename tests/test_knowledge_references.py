"""Exercise the installed-style CLI against disposable local Markdown."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from test_compatibility import cli, KIT


class KnowledgeReferences(unittest.TestCase):
    uri = "knowledge://engineering/principles/sampling.md#aliasing"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        shutil.copytree(KIT / "examples/external-knowledge", self.root, dirs_exist_ok=True)
        self.hub = self.root / "hub"
        self.note = self.root / "library/principles/sampling.md"
        self.page = self.hub / "techniques/signal-processing/sampling.md"
        self.mapping = self.root / "knowledge-sources.json"
        self.mapping.write_text('{"engineering":"library"}')

    def call(self, *args, success=True):
        result = cli(*args, "--repo", self.hub, env=dict(os.environ, AML_HOME=str(self.root)))
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return result.stdout

    def reject(self, uri):
        self.assertFalse(self.call("knowledge", "read", uri, success=False))

    def test_read_section(self):
        obj = json.loads(self.call("knowledge", "read", self.uri, "--json"))
        self.assertEqual(obj["uri"], self.uri)
        self.assertIn("fs/2", obj["text"])
        self.assertNotIn("Windowing", obj["text"])
        self.assertEqual(obj["text"].split("\n"),
                         self.note.read_text().splitlines()[obj["first_line"] - 1:obj["last_line"]])

    def test_whole_document(self):
        self.assertIn("Windowing", self.call("knowledge", "read", self.uri.split("#")[0]))

    def test_explicit_check_is_read_only(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        out = self.call("knowledge", "check", "--sources", self.mapping, "--json")
        self.assertEqual(json.loads(out), {"targets": 2, "issues": []})
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_optional(self):
        self.mapping.unlink()
        self.call("check")
        self.call("start", "--host", "lab", "--agent", "demo")
        self.assertIn("sampling.md", self.call("search", "--technique", "signal-processing", "aliasing"))
        self.reject(self.uri)

    def test_missing_file(self):
        self.note.unlink()
        self.call("check")
        report = self.call("knowledge", "check", "--json", success=False)
        self.assertIn(self.uri, report)
        self.assertNotIn(str(self.root), report)

    def test_invalid_declarations(self):
        config = self.hub / "aml.json"
        obj = json.loads(config.read_text())
        for value in ({"type": "local_markdown", "read_only": False},
                      {"type": "local_markdown", "read_only": True, "path": "library"}):
            obj["knowledge_sources"]["engineering"] = value
            config.write_text(json.dumps(obj))
            self.call("check", success=False)

    def test_unknown_source(self):
        self.page.write_text(self.page.read_text().replace("engineering", "unknown"))
        self.call("check", success=False)
        self.reject(self.uri.replace("engineering", "unknown"))

    def test_unsafe_paths(self):
        for path in ("../note.md", "%2e%2e/x.md", "/x.md", ".hidden/x.md", "tenants/x.md",
                     "hosts/x.md", "a.local.md", "AGENTS.md", "other.txt", "a.md?copy"):
            self.reject("knowledge://engineering/" + path)

    def test_linked_target(self):
        other = self.note.rename(self.root / "outside.md")
        self.note.symlink_to(other)
        self.reject(self.uri)

    def test_linked_directory(self):
        directory = self.note.parent
        other = directory.rename(self.root / "elsewhere")
        directory.symlink_to(other, target_is_directory=True)
        self.reject(self.uri)

    def test_hard_link(self):
        os.link(self.note, self.root / "elsewhere.md")
        self.reject(self.uri)

    def test_bad_mapping(self):
        for value in ('{"engineering":"."}', '{"engineering":"https://example.invalid"}',
                      '{"engineering":"library","engineering":"library"}', '[]'):
            self.mapping.write_text(value)
            self.reject(self.uri)
        self.mapping.rename(self.hub / self.mapping.name)
        self.call("knowledge", "read", self.uri, "--sources", self.hub / self.mapping.name,
                  success=False)

    def test_headings(self):
        self.note.write_text("## Aliasing\n~~~\n## Aliasing\n~~~\n### Sub\nKeep\n## Next\nDrop")
        out = self.call("knowledge", "read", self.uri)
        self.assertIn("Keep", out)
        self.assertNotIn("Drop", out)
        self.note.write_text("## Aliasing\n# ALIASING")
        self.reject(self.uri)
        self.reject(self.uri + "-missing")

    def test_case_sensitive(self):
        self.reject(self.uri.replace("sampling", "Sampling"))
        duplicate = self.note.with_name("SAMPLING.md")
        if not duplicate.exists():
            duplicate.write_text("another")
            self.reject(self.uri)

    def test_restricted(self):
        for field in ("scope: tenant:red", "draft: true", "kind: preference",
                      "status: withdrawn", "product: alpha"):
            self.note.write_text("---\n" + field + "\n---\n# Aliasing\nBlocked")
            self.reject(self.uri)

    def test_binary_and_size(self):
        for raw in (b"\x00", b"\xff", b"x" * (4194304 + 1)):
            self.note.write_bytes(b"# Aliasing\n" + raw)
            self.reject(self.uri)
