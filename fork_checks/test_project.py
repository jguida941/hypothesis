"""Cheap counterexamples for the evidence projection, not product assurance."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import project


class ProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Projection behavior is tested against a fixed historical record.
        # A newly selected product comparison must not change these fixtures.
        cls.registry = json.loads(project.git(
            "show", "e17bf44267f701f5d6c063dc6bd282be74b0707e:fork_checks/cases.json"
        ))
        cls.manifest, cls.raw, cls.suite, expected = project.load_run(
            "47591005686", cls.registry
        )
        cls.data = ({}, cls.registry, cls.manifest,
                    [json.loads(raw) for raw in cls.raw], expected)

    def test_selection_scope_is_bound_to_development_checkout(self):
        self.assertEqual(project.selection_scope("development", "development"),
                         "development-checkout")
        for branch in ("main", "master", "integration/ghostwriter-correctness", "", "fix/example"):
            with self.subTest(branch=branch):
                self.assertEqual(project.selection_scope(branch, "development"),
                                 "historical-snapshot")
        self.assertEqual(project.selection_scope("main", "main"), "historical-snapshot")

    def test_original_reports_and_projection(self):
        project.validate_run(self.manifest, self.raw, self.registry, self.suite)
        project.check_projections(project.projections(project.current())[0])

    def test_changed_report_refused(self):
        with self.assertRaisesRegex(ValueError, "Report digest mismatch"):
            project.validate_run(self.manifest, [self.raw[0] + b" ", *self.raw[1:]],
                                 self.registry, self.suite)

    def mutate(self, change, expected):
        manifest = copy.deepcopy(self.manifest)
        report = json.loads(self.raw[0])
        change(report)
        raw = json.dumps(report).encode()
        manifest["reports"][0]["sha256"] = project.digest(raw)
        with self.assertRaisesRegex(ValueError, expected):
            project.validate_run(manifest, [raw, *self.raw[1:]], self.registry, self.suite)

    def test_wrong_revision_refused_even_with_matching_digest(self):
        self.mutate(lambda r: r["candidate"].update(revision="0" * 40), "wrong revision")

    def test_incomplete_execution_refused(self):
        self.mutate(lambda r: r["candidate"].update(complete=False), "incomplete run")

    def test_missing_case_refused(self):
        self.mutate(lambda r: r["baseline"]["tests"].pop(next(iter(r["baseline"]["tests"]))),
                    "Case inventory mismatch")

    def test_unknown_status_refused(self):
        self.mutate(lambda r: next(iter(r["baseline"]["tests"].values())).update(status="GREEN"),
                    "Invalid outcome")

    def test_wrong_suite_refused(self):
        with self.assertRaisesRegex(ValueError, "Suite digest mismatch"):
            project.validate_run(self.manifest, self.raw, self.registry, self.suite + b"\n")

    def test_duplicate_job_refused(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["reports"][1]["job"] = manifest["reports"][0]["job"]
        with self.assertRaisesRegex(ValueError, "Duplicate job"):
            project.validate_run(manifest, self.raw, self.registry, self.suite)

    def test_new_current_check_requires_registration(self):
        project.check_current_cases(self.registry, self.suite)
        with self.assertRaisesRegex(ValueError, "Unregistered"):
            project.check_current_cases(self.registry, self.suite + b"\ndef test_new():\n    pass\n")
        with self.assertRaisesRegex(ValueError, "Duplicate executable"):
            project.names(b"def test_same(): pass\ndef test_same(): pass\n")

    def test_unobserved_registered_check_is_visible(self):
        state, registry, manifest, reports, expected = self.data
        registry = dict(registry, test_new_case={"issue": 14, "role": "defect", "title": "New case"})
        by_version = {e["version"]: r for e, r in zip(manifest["reports"], reports)}
        view, passed = project.render_table(
            registry, manifest["baseline"], manifest["candidate"], manifest["suite_sha256"],
            by_version, expected, manifest["run"])
        self.assertTrue(passed)
        self.assertIn("| `test_new_case` |", view)
        self.assertIn("NOT OBSERVED", view)
        self.assertNotIn("test_new_case", project.render_comparison(
            (state, registry, manifest, reports, expected)))

    def test_stale_markdown_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "view.md"
            path.write_text("old")
            with self.assertRaisesRegex(ValueError, "Stale view"):
                project.check_projections({path: "new"})
            path.write_text("new")
            project.check_projections({path: "new"})
            path.write_bytes(b"new\r\n")
            with self.assertRaisesRegex(ValueError, "Stale view"):
                project.check_projections({path: "new\n"})

    def test_table_is_a_projection_not_a_maintained_result(self):
        _, registry, manifest, reports, expected = self.data
        by_version = {e["version"]: r for e, r in zip(manifest["reports"], reports)}
        table, passed = project.render_table(
            registry, manifest["baseline"], manifest["candidate"], manifest["suite_sha256"],
            by_version, expected, manifest["run"])
        self.assertTrue(passed)
        self.assertIn("| [Literal input domain]", table)
        self.assertIn("FAIL | PASS | FAIL | PASS", table)
        self.assertIn("SKIP | SKIP | FAIL | FAIL", table)
        self.assertNotIn("FAIL | PASS", project.render_comparison(self.data))

    def test_control_failure_and_regression_refused(self):
        _, registry, manifest, reports, expected = self.data
        for case in ("test_EDU_001_explicit_placeholder", "test_GW_001_literals"):
            changed = copy.deepcopy(reports)
            changed[0]["baseline"]["tests"][case]["status"] = "PASS"
            changed[0]["candidate"]["tests"][case]["status"] = "FAIL"
            by_version = {e["version"]: r for e, r in zip(manifest["reports"], changed)}
            table, passed = project.render_table(
                registry, manifest["baseline"], manifest["candidate"], manifest["suite_sha256"],
                by_version, expected, manifest["run"])
            self.assertFalse(passed)
            self.assertIn("Comparison check failed", table)

    def test_unexpected_skip_refused(self):
        _, registry, manifest, reports, expected = self.data
        changed = copy.deepcopy(reports)
        changed[1]["candidate"]["tests"]["test_GW_007_template_expression"]["status"] = "SKIP"
        by_version = {e["version"]: r for e, r in zip(manifest["reports"], changed)}
        _, passed = project.render_table(
            registry, manifest["baseline"], manifest["candidate"], manifest["suite_sha256"],
            by_version, expected, manifest["run"])
        self.assertFalse(passed)

    def test_retained_pass_loss_refused_even_when_upstream_fails(self):
        _, registry, manifest, reports, expected = self.data
        by_version = {e["version"]: copy.deepcopy(r)
                      for e, r in zip(manifest["reports"], reports)}
        name = "test_GW_001_literals"
        floor = {("3.12", name), ("3.14", name)}
        by_version["3.12"]["candidate"]["tests"][name]["status"] = "FAIL"
        table, passed = project.render_table(
            registry, manifest["baseline"], manifest["candidate"], manifest["suite_sha256"],
            by_version, expected, manifest["run"], required_passes=floor)
        self.assertFalse(passed)
        self.assertIn("previously passing fork check is FAIL", table)
        # An unresolved FAIL/FAIL remains allowed without a prior PASS.
        _, passed_without_floor = project.render_table(
            registry, manifest["baseline"], manifest["candidate"], manifest["suite_sha256"],
            by_version, expected, manifest["run"])
        self.assertTrue(passed_without_floor)

    def test_preserved_check_cannot_disappear_or_become_inapplicable(self):
        _, registry, manifest, reports, expected = self.data
        by_version = {e["version"]: copy.deepcopy(r)
                      for e, r in zip(manifest["reports"], reports)}
        name = "test_GW_001_literals"
        floor = {("3.12", name)}
        self.assertEqual(
            project.preservation_problems(by_version, expected - {name}, floor),
            [f"{name} (3.12): previously passing case missing"])
        by_version["3.12"]["baseline"]["tests"][name]["status"] = "SKIP"
        by_version["3.12"]["candidate"]["tests"][name]["status"] = "SKIP"
        changed_registry = copy.deepcopy(registry)
        changed_registry[name]["min_python"] = "3.14"
        _, passed = project.render_table(
            changed_registry, manifest["baseline"], manifest["candidate"],
            manifest["suite_sha256"], by_version, expected, manifest["run"],
            required_passes=floor)
        self.assertFalse(passed)

    def test_floor_uses_all_retained_runs_not_selected_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "records/comparisons/1").mkdir(parents=True)
            (root / "records/comparisons/2").mkdir(parents=True)
            (root / "state.json").write_text(json.dumps({"comparison_run": "2"}))

            def fake_load(run, registry):
                # Separate observations; the second run loses the earlier pass.
                name = "test_a" if run == "1" else "test_b"
                raw = json.dumps({"candidate": {"tests": {
                    name: {"status": "PASS"},
                    "test_unresolved": {"status": "FAIL"},
                }}}).encode()
                return {"reports": [{"version": "3.12"}]}, [raw], b"", set()

            with patch.object(project, "FORK", root), patch.object(
                    project, "RECORDS", root / "records/comparisons"), patch.object(
                    project, "load_run", side_effect=fake_load):
                self.assertEqual(project.retained_passes({}),
                                 {("3.12", "test_a"), ("3.12", "test_b")})
                (root / "records/comparisons/2").rmdir()
                with self.assertRaisesRegex(ValueError, "Selected comparison record missing"):
                    project.retained_passes({})

    def test_retained_passes_keep_unresolved_and_version_scope_distinct(self):
        floor = project.observed_passes(self.manifest, self.raw)
        self.assertIn(("3.12", "test_GW_001_literals"), floor)
        self.assertIn(("3.14", "test_GW_005_nested_format"), floor)
        self.assertNotIn(("3.12", "test_GW_007_template_expression"), floor)
        self.assertNotIn(("3.14", "test_GW_007_template_expression"), floor)
        _, registry, manifest, reports, expected = self.data
        by_version = {e["version"]: r for e, r in zip(manifest["reports"], reports)}
        _, passed = project.render_table(
            registry, manifest["baseline"], manifest["candidate"], manifest["suite_sha256"],
            by_version, expected, manifest["run"], required_passes=floor)
        self.assertTrue(passed)

    def test_inconsistent_pytest_exit_refused(self):
        self.mutate(lambda r: r["baseline"].update(pytest_exit=0), "Inconsistent pytest exit")

    def test_screenshot_presence_and_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "records/upstream"
            folder.mkdir(parents=True)
            raw = b"\x89PNG\r\n\x1a\nfixture"
            row = {"file": "pr-1.png", "title": "fixture",
                   "source": "https://github.com/example/example/pull/1",
                   "sha256": project.digest(raw)}
            (folder / "screenshots.json").write_text(json.dumps([row]))
            with patch.object(project, "FORK", root):
                section, missing = project.screenshots()
                self.assertEqual(missing, ["pr-1.png"])
                self.assertNotIn("![", section)
                path = folder / "pr-1.png"
                path.write_bytes(raw)
                section, missing = project.screenshots()
                self.assertEqual(missing, [])
                self.assertIn("![fixture](records/upstream/pr-1.png)", section)
                path.write_bytes(raw + b"x")
                with self.assertRaisesRegex(ValueError, "Original screenshot bytes differ"):
                    project.screenshots()

    def test_screenshot_crop_identity_and_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "records/upstream"
            folder.mkdir(parents=True)

            def header(width, height):
                return (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                        + width.to_bytes(4, "big") + height.to_bytes(4, "big")
                        + b"\x08\x06\x00\x00\x00" + b"\x00" * 4)

            original, crop = header(20, 10), header(15, 7)
            (folder / "pr-1.png").write_bytes(original)
            row = {
                "file": "pr-1.png", "title": "fixture",
                "source": "https://github.com/example/example/pull/1",
                "sha256": project.digest(original),
                "crop": {"file": "pr-1-crop.png", "source_size": [20, 10],
                         "box": [2, 1, 17, 8], "sha256": project.digest(crop),
                         "pixel_sha256": "1" * 64},
            }
            manifest = folder / "screenshots.json"
            manifest.write_text(json.dumps([row]))
            with patch.object(project, "FORK", root):
                _, missing = project.screenshots()
                self.assertEqual(missing, ["pr-1-crop.png"])
                path = folder / "pr-1-crop.png"
                path.write_bytes(crop)
                section, missing = project.screenshots()
                self.assertEqual(missing, [])
                self.assertIn("![fixture](records/upstream/pr-1-crop.png)", section)
                path.write_bytes(crop + b"x")
                with self.assertRaisesRegex(ValueError, "Display crop bytes differ"):
                    project.screenshots()
                path.write_bytes(crop)
                row["crop"]["box"] = [2, 1, 21, 8]
                manifest.write_text(json.dumps([row]))
                with self.assertRaisesRegex(ValueError, "Invalid crop bounds"):
                    project.screenshots()
                row["crop"]["box"] = [2, 1, 18, 8]
                manifest.write_text(json.dumps([row]))
                with self.assertRaisesRegex(ValueError, "Display crop dimensions differ"):
                    project.screenshots()

if __name__ == "__main__":
    unittest.main()
