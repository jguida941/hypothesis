"""Counterfactuals for the offline organization layer, not product tests."""
import json
from pathlib import Path
import shutil
import subprocess
import io
import zipfile
import tempfile
import unittest

import manage as m


class Organization(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(m.ROOT / "fork", self.root / "fork", ignore=shutil.ignore_patterns("*.png", "__pycache__"))
        for p in m.VIEWS:
            shutil.copyfile(m.ROOT / p, self.root / p)
        self.path = self.root / m.RUNS / "47591005686"
        register = self.root / "fork/work.toml"
        current = m.work(self.root)["comparison_run"]
        register.write_text(register.read_text().replace(f"comparison_run = {current}", "comparison_run = 47591005686"))
        self.manifest = m.decode((self.path / "manifest.json").read_bytes())
        self.suite, _ = m.unpack((self.path / "python-3.12.zip").read_bytes())
        self.reports = {v: m.unpack((self.path / f"python-{v}.zip").read_bytes())[1] for v in ("3.12", "3.14")}
        self.cases = m.catalog(self.root)
        self.render()

    def render(self):
        for path, data in m.views(self.root)[0].items():
            (self.root / path).write_bytes(data)

    def validate(self):
        return m.validate(self.manifest, self.suite, self.reports, self.cases)

    def mutate(self, version, change):
        obj = m.decode(self.reports[version]); change(obj)
        self.reports[version] = json.dumps(obj).encode()
        self.manifest["jobs"][version]["report_sha256"] = m.digest(self.reports[version])

    def test_real_reports_and_generated_bytes(self):
        _, _, names, reports = self.validate()
        self.assertEqual(len(names), 16)
        for report in reports.values():
            self.assertEqual(report["baseline"]["tests"]["test_GW_001_literals"]["status"], "FAIL")
            self.assertEqual(report["candidate"]["tests"]["test_GW_001_literals"]["status"], "PASS")
        views, _ = m.views(self.root)
        self.assertEqual(views[m.VIEWS[0]], (self.root / m.VIEWS[0]).read_bytes())

    def test_stale_view(self):
        (self.root / m.VIEWS[0]).write_text("false claims\n")
        with self.assertRaisesRegex(ValueError, "Stale projection"):
            m.check(self.root, allow_missing=True)

    def test_wrong_report_bytes(self):
        self.reports["3.12"] += b" "
        with self.assertRaisesRegex(ValueError, "Report digest mismatch"):
            self.validate()

    def test_missing_case_even_with_new_digest(self):
        self.mutate("3.12", lambda o: o["candidate"]["tests"].pop("test_GW_001_literals"))
        with self.assertRaisesRegex(ValueError, "Incomplete or inconsistent"):
            self.validate()

    def test_wrong_revision_even_with_new_digest(self):
        self.mutate("3.14", lambda o: o["candidate"].update(revision="a" * 40))
        with self.assertRaisesRegex(ValueError, "revision mismatch"):
            self.validate()

    def test_wrong_suite_even_with_new_digest(self):
        self.mutate("3.12", lambda o: o.update(suite_sha256="a" * 64))
        with self.assertRaisesRegex(ValueError, "suite identity mismatch"):
            self.validate()

    def test_duplicate_json_key(self):
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            m.decode(b'{"tests":{},"tests":{}}')

    def test_blocked_report_never_manufactures_outcomes(self):
        def block(o):
            obj = o["candidate"]
            obj.pop("pytest_exit")
            obj.update(complete=False, tests={}, blocker="build failed")
        self.mutate("3.12", block)
        _, _, _, reports = self.validate()
        self.assertFalse(reports["3.12"]["candidate"]["complete"])
        self.assertEqual(reports["3.12"]["candidate"]["tests"], {})

    def test_screenshot_missing_and_wrong_bytes(self):
        _, (_, _, _, rows) = m.views(self.root)
        self.assertFalse(any(present for _, present in rows))
        self.assertIn(b"Pending publication", m.views(self.root)[0][m.VIEWS[1]])
        (self.root / m.UPSTREAM / rows[0][0]["file"]).write_bytes(b"not an image")
        with self.assertRaisesRegex(ValueError, "Screenshot bytes differ"):
            m.views(self.root)

    def test_archive_tamper(self):
        p = self.path / "python-3.12.zip"
        p.write_bytes(p.read_bytes() + b"tamper")
        with self.assertRaisesRegex(ValueError, "Archive digest mismatch"):
            m.views(self.root)

    def test_complete_check_on_real_local_git_fixture(self):
        def git(*args):
            return subprocess.check_output(["git", "-C", str(self.root), *args], stderr=subprocess.DEVNULL).strip().decode()
        git("init", "-b", "master")
        git("config", "user.email", "fixture@example.invalid")
        git("config", "user.name", "Local fixture")
        (self.root / "hypothesis").mkdir()
        (self.root / "hypothesis/source.txt").write_text("baseline")
        git("add", "hypothesis")
        git("commit", "-m", "fixture baseline")
        baseline = git("rev-parse", "HEAD")
        git("switch", "-c", "fixture-candidate")
        (self.root / "fork_checks").mkdir()
        (self.root / "fork_checks/test_correctness.py").write_bytes(self.suite)
        git("add", "fork_checks")
        git("commit", "-m", "fixture suite")
        candidate = git("rev-parse", "HEAD")
        for v in self.reports:
            self.mutate(v, lambda o: (o["baseline"].update(revision=baseline), o["candidate"].update(revision=candidate)))
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("suite/test_correctness.py", self.suite)
                z.writestr("comparison.json", self.reports[v])
            raw = buf.getvalue()
            (self.path / f"python-{v}.zip").write_bytes(raw)
            self.manifest["jobs"][v]["archive_sha256"] = m.digest(raw)
        (self.path / "manifest.json").write_text(json.dumps(self.manifest))
        self.render()
        with self.assertRaisesRegex(ValueError, "Original screenshots missing"):
            m.check(self.root)
        m.check(self.root, allow_missing=True)
        for item, _ in m.screenshot_rows(self.root):
            name = item["file"]
            shutil.copyfile(m.ROOT / m.UPSTREAM / name, self.root / m.UPSTREAM / name)
        self.render()
        m.check(self.root)
        (self.root / "fork_checks/test_correctness.py").write_text("def test_unregistered(): pass\n")
        with self.assertRaisesRegex(ValueError, "unregistered tests"):
            m.check(self.root)

    def test_repeat_capture_refuses_existing_run(self):
        class Args:
            run = 47591005686
        with self.assertRaisesRegex(ValueError, "immutable"):
            m.capture(self.root, Args())


if __name__ == "__main__":
    unittest.main()
