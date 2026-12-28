from test_capture_sync import Sandbox, aml


class Lifecycle(Sandbox):
    def key(self, path):
        return aml.parse_frontmatter(path.read_text())["id"]

    def test_revoke(self):
        first = self.note("probeUnique [ref: demo-id]")
        original = first.read_bytes()
        self.assertEqual(self.sync().returncode, 0)
        self.assertIn("demo-id", self.call("dream", "stats").stdout)
        event = self.capture("--target", self.key(first), "--body", "withdrawUnique", kind="revoke")
        self.assertEqual(event.returncode, 0, event.stderr)
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(original, first.read_bytes())
        self.assertEqual(self.call("search", "probeUnique|withdrawUnique").returncode, 1)
        self.assertNotIn(first.name, self.call("dream", "triage").stdout)
        self.assertNotIn("demo-id", self.call("dream", "stats").stdout)
        self.assertEqual(self.call("check").returncode, 0)
        self.assertEqual(self.git("status", "--porcelain", "--", "inbox"), "")

    def test_duplicate_revoke(self):
        first = self.note()
        for rc in [0, 1]:
            r = self.capture("--target", self.key(first), "--body", "retired", kind="revoke")
            self.assertEqual(r.returncode, rc)

    def test_correction(self):
        first = self.note("incompleteExample")
        edited = self.capture("--corrects", self.key(first), "--body", "updatedExample")
        self.assertEqual(edited.returncode, 0)
        self.assertEqual(self.call("search", "incompleteExample").returncode, 1)
        self.assertEqual(self.call("search", "updatedExample").returncode, 0)

    def test_invalid_target(self):
        r = self.capture("--target", "missing", "--body", "x", kind="revoke")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_supplement(self):
        p = self.repo / "inbox" / "legacy.md"
        p.write_text("---\nid: old\nproduct_hint: ''\n---\n# EmptyLine\n- Observation: \n")
        self.assertEqual(self.call("search", "EmptyLine").returncode, 1)
        r = self.capture("--supplements", p.name, "--body", "restoredSample")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.call("search", "restoredSample").returncode, 0)

    def test_invalid_supplement(self):
        self.assertEqual(self.capture("--supplements", self.note().name, "--body", "x").returncode, 1)

    def test_missing_body(self):
        self.assertEqual(self.capture("--target", self.key(self.note()), kind="revoke").returncode, 1)

    def test_draft(self):
        self.capture()
        self.assertEqual(self.call("search", "Drift").returncode, 1)

    def test_invalid_run(self):
        p = self.note("InvalidRunSample")
        p.write_text(p.read_text().replace("valid_run: true", "valid_run: false"))
        self.assertEqual(self.call("search", "InvalidRunSample").returncode, 1)
        self.assertNotIn(p.name, self.call("dream", "triage").stdout)
        self.assertEqual(self.sync().returncode, 0)
        self.assertIn(p.name, self.git("ls-files", "--others"))

    def test_duplicate_id(self):
        (self.repo / "inbox" / "copy.md").write_bytes(self.note().read_bytes())
        self.assertEqual(self.call("check").returncode, 1)

    def test_work_only(self):
        self.policy(capture_policy={"work_only": True})
        f = self.repo / "inbox" / "sample.md"
        f.write_text("---\nkind: personal\n---\nSyntheticPrivateMarker\n")
        self.assertEqual(self.call("search", "SyntheticPrivateMarker").returncode, 1)
        self.assertNotIn(f.name, self.call("dream", "triage").stdout)
        self.assertIn("Work records only", self.call("start").stdout)

    def test_uncommitted_withdrawal(self):
        p = self.note()
        self.capture("--target", self.key(p), "--body", "invalid", kind="revoke")
        self.assertNotEqual(self.sync().returncode, 0)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_anomaly_evidence(self):
        source = self.capture("--product", "alpha", "--body", "Trace", kind="transcript")
        trace = self.key(aml.Path(source.stdout.strip()))
        r = self.capture("--product", "alpha", "--body", "Stable reading",
                         "--evidence", trace, kind="anomaly")
        self.assertEqual(r.returncode, 0)
        check = self.call("check")
        self.assertEqual(check.returncode, 0, check.stdout)
