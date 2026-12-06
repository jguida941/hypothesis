"""Fork-only evidence projection. No native tests or remote writes."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FORK = ROOT / "fork_checks"
REPO = "https://github.com/jguida941/hypothesis"
RECORDS = FORK / "records" / "comparisons"
DOCS = ("README.md", "MISSION.md", "AGENTS.md", "CORRECTNESS_LOG.md",
        "fork_checks/WORKFLOW.md", "fork_checks/UPSTREAM.md",
        "fork_checks/templates/defect.md", "fork_checks/templates/documentation.md")
STATUSES = {"PASS", "FAIL", "SKIP", "ERROR"}
VERSIONS = ("3.12", "3.14")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def load(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sha(value, length):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{" + str(length) + "}", value),
            f"Invalid digest or revision: {value}")
    return value


def number(value):
    require(isinstance(value, str) and re.fullmatch(r"[1-9][0-9]*", value),
            f"Invalid identity: {value}")
    return value


def names(source):
    found = [node.name for node in ast.parse(source).body
             if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
    require(len(found) == len(set(found)), "Duplicate executable test name")
    return set(found)


def check_current_cases(registry, source):
    expected = names(source)
    require(expected and expected <= registry.keys(), "Unregistered or empty current executable suite")


def validate_report(raw, version, baseline, candidate, suite_sha, expected):
    report = json.loads(raw, object_pairs_hook=unique)
    require(report["python"].startswith(version + "."), "Interpreter mismatch")
    require(report["suite_sha256"] == suite_sha, "Wrong suite")
    for side, revision in (("baseline", baseline), ("candidate", candidate)):
        value = report[side]
        require(value["revision"] == revision and value["complete"] is True,
                f"{side}: wrong revision or incomplete run")
        require(set(value["tests"]) == expected, "Case inventory mismatch")
        for test in value["tests"].values():
            require(test["status"] in STATUSES and isinstance(test["message"], str),
                    "Invalid outcome")
        expected_exit = int(any(t["status"] in {"FAIL", "ERROR"}
                                for t in value["tests"].values()))
        require(type(value["pytest_exit"]) is int and value["pytest_exit"] == expected_exit,
                "Inconsistent pytest exit")
    return report


def validate_run(manifest, reports, registry, suite):
    require(manifest["schema"] == 1, "Unsupported run schema")
    number(manifest["run"])
    for key in ("baseline", "candidate"):
        sha(manifest[key], 40)
    require(manifest["baseline"] != manifest["candidate"], "Identical revisions")
    suite_sha = sha(manifest["suite_sha256"], 64)
    require(digest(suite) == suite_sha, "Suite digest mismatch")
    expected = names(suite)
    require(expected and expected <= registry.keys(), "Missing case registry entries")
    versions, jobs, artifacts = set(), set(), set()
    require(len(manifest["reports"]) == len(reports) == len(VERSIONS), "Incomplete report matrix")
    for entry, raw in zip(manifest["reports"], reports):
        version = entry["version"]
        require(version in VERSIONS and version not in versions, "Duplicate or invalid interpreter")
        versions.add(version)
        require(entry["file"] == f"python-{version}.json", "Unexpected report filename")
        job, artifact = number(entry["job"]), number(entry["artifact"])
        require(job not in jobs and artifact not in artifacts, "Duplicate job or artifact")
        jobs.add(job)
        artifacts.add(artifact)
        require(digest(raw) == sha(entry["sha256"], 64), "Report digest mismatch")
        validate_report(raw, version, manifest["baseline"], manifest["candidate"], suite_sha, expected)
    require(versions == set(VERSIONS), "Missing required interpreter")
    return expected


def load_registry():
    registry = load(FORK / "cases.json")
    for name, row in registry.items():
        require(name.startswith("test_") and row["role"] in {"defect", "control"},
                "Invalid case registry entry")
        issue = row["issue"]
        require((type(issue) is int and issue > 0) or
                (isinstance(issue, str) and re.fullmatch(
                    r"https://github\.com/HypothesisWorks/hypothesis/issues/[1-9][0-9]*", issue)),
                "Invalid issue owner")
        title = row["title"]
        require(isinstance(title, str) and title.strip() and not any(c in title for c in "|\r\n<>"),
                "Invalid case title")
        require(row.get("min_python", "3.12") in VERSIONS, "Invalid case version scope")
    return registry


def load_run(run, registry):
    run = number(run)
    folder = RECORDS / run
    manifest = load(folder / "run.json")
    require(manifest["run"] == run, "Run directory mismatch")
    reports = []
    for entry in manifest["reports"]:
        require(re.fullmatch(r"3\.\d+", entry["version"]) and
                entry["file"] == f"python-{entry['version']}.json", "Invalid report path")
        reports.append((folder / entry["file"]).read_bytes())
    for side in ("baseline", "candidate"):
        revision = sha(manifest[side], 40)
        require(git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
                == revision, "Revision unavailable")
    suite = git("show", manifest["candidate"] + ":fork_checks/test_correctness.py")
    expected = validate_run(manifest, reports, registry, suite)
    return manifest, reports, suite, expected


def selection_scope(actual_branch, expected_branch):
    """A branch snapshot is never a second live work selector."""
    return "development-checkout" if actual_branch == expected_branch == "development" else "historical-snapshot"


def current():
    state = load(FORK / "state.json")
    require(state["schema"] == 1 and type(state["revision"]) is int, "Invalid state")
    require(type(state["selected_issue"]) is int and state["selected_issue"] > 0
            and type(state["next_issue"]) is int and state["next_issue"] > 0
            and isinstance(state["next_action"], str) and state["next_action"].strip(),
            "Invalid work selection")
    registry = load_registry()
    manifest, reports, _, expected = load_run(state["comparison_run"], registry)
    return state, registry, manifest, [json.loads(raw) for raw in reports], expected


def observed_passes(manifest, reports):
    """Preserve witnessed candidate passes, not acceptance dispositions."""
    return {
        (entry["version"], name)
        for entry, raw in zip(manifest["reports"], reports)
        for name, result in json.loads(raw)["candidate"]["tests"].items()
        if result["status"] == "PASS"
    }


def retained_passes(registry):
    """Use every validated retained comparison, not a movable selected view."""
    selected = number(load(FORK / "state.json")["comparison_run"])
    runs = sorted(folder.name for folder in RECORDS.iterdir() if folder.is_dir())
    require(selected in runs, "Selected comparison record missing")
    passes = set()
    for run in runs:
        manifest, reports, _, _ = load_run(run, registry)
        passes.update(observed_passes(manifest, reports))
    return passes


def preservation_problems(reports, expected, required_passes):
    problems = []
    for version, name in sorted(required_passes):
        if name not in expected:
            problems.append(f"{name} ({version}): previously passing case missing")
        else:
            status = reports[version]["candidate"]["tests"][name]["status"]
            if status != "PASS":
                problems.append(f"{name} ({version}): previously passing fork check is {status}")
    return problems


def render_comparison(data):
    """The maintained page links evidence; it does not contain outcome rows."""
    _, _, m, _, _ = data
    run = m["run"]
    actions = REPO + "/actions/runs/" + run
    lines = [
        "<!-- Generated by fork_checks/project.py render. Do not edit. -->",
        "# Upstream versus fork", "",
        f"[CI comparison runs]({REPO}/actions/workflows/fork-correctness.yml)",
        "",
        "Open the CI run summary for the comparison table. GitHub Actions and retained",
        "original reports own observed outcomes. The issues own acceptance decisions.",
        "This page indexes a selected historical evidence record, not the current branch.",
        "",
        f"Selected evidence: [run {run}]({actions})",
        f"Baseline: [`{m['baseline'][:8]}`]({REPO}/commit/{m['baseline']})",
        f"Candidate: [`{m['candidate'][:8]}`]({REPO}/commit/{m['candidate']})",
        f"Suite SHA-256: `{m['suite_sha256']}`", "",
        "| Interpreter | CI job | Retained original report |",
        "| --- | --- | --- |",
    ]
    for entry in m["reports"]:
        lines.append(f"| {entry['version']} | [job]({actions}/job/{entry['job']}) | "
                     f"[report](fork_checks/records/comparisons/{run}/{entry['file']}) |")
    lines += [
        "", "## Reproduce this checkpoint", "", "```sh",
        f"git checkout --detach {m['candidate']}",
        f"python fork_checks/compare.py --baseline {m['baseline']} "
        f"--candidate {m['candidate']} --output ../comparison",
        "```", "",
        "Repeat with separate output directories on the recorded interpreters.",
        "From the maintained fork checkout, run `python3 -B fork_checks/project.py table`",
        "to display a local comparison of the selected retained reports.",
        "No result table is maintained in Markdown.", "",
        "See the [development process](fork_checks/WORKFLOW.md),",
        "[retained run records](fork_checks/records/comparisons/), and",
        "[work selection](fork_checks/state.json).", "",
        "- [First blocked run](https://github.com/jguida941/hypothesis/actions/runs/47588698220):",
        "  package builds failed before test execution; see [#12](https://github.com/jguida941/hypothesis/issues/12).",
        "",
    ]
    return "\n".join(lines)


def render_table(registry, baseline, candidate, suite_sha, reports, expected, run, attempt=None,
                 required_passes=()):
    lines = [
        "# Upstream and fork comparison", "",
        f"Run: [{run}]({REPO}/actions/runs/{run})",
        f"Upstream: `{baseline}`", f"Fork: `{candidate}`",
        f"Suite SHA-256: `{suite_sha}`",
    ]
    if attempt is not None:
        lines.append(f"Run attempt: {attempt}")
    for version in VERSIONS:
        lines.append(f"Python {version}: `{reports[version]['python']}`")
    lines.extend(["", "Observed outcomes, not accepted repairs.", ""])
    problems = preservation_problems(reports, expected, required_passes)
    for role, heading in (("defect", "Defect checks"), ("control", "Compatibility controls")):
        lines += [
            f"## {heading}", "",
            "| Case | 3.12 upstream | 3.12 fork | 3.14 upstream | 3.14 fork |",
            "| --- | --- | --- | --- | --- |",
        ]
        for name in sorted(expected):
            row = registry[name]
            if row["role"] != role:
                continue
            issue = row["issue"]
            url = f"{REPO}/issues/{issue}" if isinstance(issue, int) else issue
            cells = []
            for version in VERSIONS:
                pair = tuple(reports[version][side]["tests"][name]["status"]
                             for side in ("baseline", "candidate"))
                cells.extend(pair)
                applicable = VERSIONS.index(version) >= VERSIONS.index(row.get("min_python", "3.12"))
                if not applicable:
                    invalid = pair != ("SKIP", "SKIP")
                else:
                    invalid = (any(s in {"SKIP", "ERROR"} for s in pair)
                               or pair == ("PASS", "FAIL")
                               or (role == "control" and pair != ("PASS", "PASS")))
                if invalid:
                    problems.append(f"{name} ({version}): {' / '.join(pair)}")
            lines.append(f"| [{row['title']}]({url}) | " + " | ".join(cells) + " |")
        lines.append("")
    unobserved = sorted(registry.keys() - expected)
    if unobserved:
        lines += ["## Registered cases outside the observed suite", "",
                  "These cases have no outcome at the selected run's suite identity.", "",
                  "| Check | Owner | Observation |", "| --- | --- | --- |"]
        for name in unobserved:
            row = registry[name]
            issue = row["issue"]
            url = f"{REPO}/issues/{issue}" if isinstance(issue, int) else issue
            lines.append(f"| `{name}` | [issue]({url}) | NOT OBSERVED |")
        lines.append("")
    lines += [
        "FAIL/PASS is a candidate improvement; inspect the precise upstream failure.",
        "FAIL/FAIL remains unresolved unless a previous fork PASS must be preserved.",
        "SKIP/SKIP is expected only outside a case's version scope.",
        "Original reports, build and pytest logs, JUnit, and the owning issue retain their authority.",
        "",
    ]
    if problems:
        lines.extend(["## Comparison check failed", "", *[f"- {p}" for p in problems], ""])
    else:
        lines.extend(["No control failures, unexpected skips or detected regressions.", ""])
    return "\n".join(lines), not problems


def ci_summary(args):
    registry = load_registry()
    baseline, candidate = sha(args.baseline, 40), sha(args.candidate, 40)
    require(git("rev-parse", "HEAD").decode().strip() == candidate, "Wrong summary checkout")
    require(baseline != candidate, "Identical revisions")
    git("rev-parse", "--verify", baseline + "^{commit}")
    suite = git("show", candidate + ":fork_checks/test_correctness.py")
    suite_sha = digest(suite)
    expected = names(suite)
    require(expected and expected <= registry.keys(), "Missing case registry entries")
    reports = {}
    for version, path in args.report:
        require(version in VERSIONS and version not in reports, "Invalid or duplicate interpreter")
        reports[version] = validate_report(Path(path).read_bytes(), version, baseline,
                                           candidate, suite_sha, expected)
    require(set(reports) == set(VERSIONS), "Incomplete report matrix")
    required_passes = retained_passes(registry)
    table, passed = render_table(registry, baseline, candidate, suite_sha, reports, expected,
                                 number(args.run), number(args.attempt), required_passes)
    print(table)
    return 0 if passed else 1


def png_size(raw):
    require(len(raw) >= 33 and raw[:8] == b"\x89PNG\r\n\x1a\n"
            and raw[8:16] == b"\x00\x00\x00\rIHDR", "Invalid PNG header")
    return [int.from_bytes(raw[i:i + 4], "big") for i in (16, 20)]


def screenshots():
    rows = load(FORK / "records/upstream/screenshots.json")
    lines = ["<!-- screenshots:start -->", ""]
    missing = []
    for row in rows:
        filename = row["file"]
        require(re.fullmatch(r"pr-[0-9]+\.png", filename), "Invalid screenshot path")
        path = FORK / "records/upstream" / filename
        if path.exists():
            raw = path.read_bytes()
            require(raw.startswith(b"\x89PNG\r\n\x1a\n") and digest(raw) == row["sha256"],
                    f"Original screenshot bytes differ: {filename}")
            display = filename
            if "crop" in row:
                crop = row["crop"]
                display = crop["file"]
                require(display == filename.removesuffix(".png") + "-crop.png",
                        "Invalid screenshot crop path")
                require(png_size(raw) == crop["source_size"], "Original screenshot dimensions differ")
                box = crop["box"]
                require(isinstance(box, list) and len(box) == 4
                        and all(type(value) is int for value in box), "Invalid crop bounds")
                left, top, right, bottom = box
                width, height = crop["source_size"]
                require(0 <= left < right <= width and 0 <= top < bottom <= height,
                        "Invalid crop bounds")
                sha(crop["pixel_sha256"], 64)
                derived = FORK / "records/upstream" / display
                if not derived.exists():
                    missing.append(display)
                    lines += [f"- Display crop pending upload: [{row['title']}]({row['source']})."]
                    continue
                crop_raw = derived.read_bytes()
                require(digest(crop_raw) == sha(crop["sha256"], 64),
                        f"Display crop bytes differ: {display}")
                require(png_size(crop_raw) == [right - left, bottom - top],
                        "Display crop dimensions differ")
            lines += [f"[![{row['title']}](records/upstream/{display})]({row['source']})", ""]
        else:
            missing.append(filename)
            lines += [f"- Original screenshot pending upload: [{row['title']}]({row['source']})."]
    lines += ["", "<!-- screenshots:end -->"]
    return "\n".join(lines), missing


def projections(data):
    section, missing = screenshots()
    path = FORK / "UPSTREAM.md"
    original = path.read_text(encoding="utf-8")
    require(original.count("<!-- screenshots:start -->") == 1 and
            original.count("<!-- screenshots:end -->") == 1, "Invalid screenshot section")
    upstream = re.sub(r"<!-- screenshots:start -->.*?<!-- screenshots:end -->",
                      lambda _: section, original, flags=re.S)
    return {ROOT / "CORRECTNESS_LOG.md": render_comparison(data), path: upstream}, missing


def record(args):
    registry = load_registry()
    manifest = {"schema": 1, "run": number(args.run), "baseline": sha(args.baseline, 40),
                "candidate": sha(args.candidate, 40), "suite_sha256": "", "reports": []}
    suite = git("show", manifest["candidate"] + ":fork_checks/test_correctness.py")
    git("rev-parse", "--verify", manifest["baseline"] + "^{commit}")
    manifest["suite_sha256"] = digest(suite)
    reports = []
    for version, job, artifact, path in sorted(args.report):
        raw = Path(path).read_bytes()
        reports.append(raw)
        manifest["reports"].append({"version": version, "job": job, "artifact": artifact,
                                    "file": f"python-{version}.json", "sha256": digest(raw)})
    validate_run(manifest, reports, registry, suite)
    folder = RECORDS / manifest["run"]
    folder.mkdir(parents=True, exist_ok=False)
    for entry, raw in zip(manifest["reports"], reports):
        (folder / entry["file"]).write_bytes(raw)
    (folder / "run.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Recorded {args.run}. Select it explicitly in state.json; do not edit old records.")


def check_projections(files):
    for path, content in files.items():
        require(path.read_bytes() == content.encode("utf-8"), f"Stale view: {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("orient", "render", "check", "table"):
        p = sub.add_parser(command)
        if command == "check":
            p.add_argument("--allow-missing-screenshots", action="store_true")
    p = sub.add_parser("record")
    p.add_argument("--run", required=True)
    p.add_argument("--baseline", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--report", action="append", nargs=4, required=True,
                   metavar=("VERSION", "JOB", "ARTIFACT", "JSON"))
    p = sub.add_parser("ci-summary")
    p.add_argument("--run", required=True)
    p.add_argument("--attempt", required=True)
    p.add_argument("--baseline", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--report", action="append", nargs=2, required=True, metavar=("VERSION", "JSON"))
    args = parser.parse_args()
    if args.command == "ci-summary":
        return ci_summary(args)
    if args.command == "record":
        record(args)
        return 0
    data = current()
    if args.command == "table":
        _, registry, manifest, reports, expected = data
        by_version = {e["version"]: r for e, r in zip(manifest["reports"], reports)}
        table, passed = render_table(registry, manifest["baseline"], manifest["candidate"],
                                     manifest["suite_sha256"], by_version, expected, manifest["run"])
        print(table)
        return 0 if passed else 1
    files, missing = projections(data)
    if args.command == "render":
        for path, content in files.items():
            path.write_bytes(content.encode("utf-8"))
    elif args.command == "check":
        check_projections(files)
        check_current_cases(data[1], (FORK / "test_correctness.py").read_bytes())
        retained_passes(data[1])
        for name in DOCS:
            prose = (ROOT / name).read_text(encoding="utf-8")
            require("\u2014" not in prose, f"Em dash in maintained prose: {name}")
            for target in re.findall(r"\]\(([^)\s]+)\)", prose):
                target = target.split("#", 1)[0]
                if target and "://" not in target:
                    require((ROOT / name).parent.joinpath(target).exists(),
                            f"Missing local link in {name}: {target}")
        if missing and not args.allow_missing_screenshots:
            print("BLOCKED: screenshot evidence missing: " + ", ".join(missing))
            return 2
        print("Projection and source checks passed; no semantic acceptance implied.")
    else:
        state, _, manifest, _, _ = data
        actual_branch = git("branch", "--show-current").decode().strip()
        baseline_ref = state["baseline_ref"]
        require(baseline_ref == "refs/remotes/origin/master", "Unexpected baseline ref")
        baseline_tip = subprocess.run(["git", "rev-parse", "--verify", baseline_ref], cwd=ROOT,
                                      capture_output=True, text=True)
        baseline_tip = baseline_tip.stdout.strip() if baseline_tip.returncode == 0 else None
        print(json.dumps({"branch": actual_branch,
                          "expected_branch": state["branch"],
                          "selection_scope": selection_scope(actual_branch, state["branch"]),
                          "selection_owner": REPO + "/blob/development/fork_checks/state.json",
                          "head": git("rev-parse", "HEAD").decode().strip(),
                          "observed_baseline_ref": baseline_tip,
                          "baseline_matches_tested": baseline_tip == manifest["baseline"] if baseline_tip else None,
                          "dirty": git("status", "--short").decode().splitlines(),
                          "selected_issue": REPO + "/issues/" + str(state["selected_issue"]),
                          "next_action": state["next_action"],
                          "next_issue": state["next_issue"],
                          "tested_candidate": manifest["candidate"],
                          "tested_baseline": manifest["baseline"],
                          "working_suite_matches_tested": digest((FORK / "test_correctness.py").read_bytes()) == manifest["suite_sha256"],
                          "unobserved_checks": sorted(data[1].keys() - data[4]),
                          "tracked_product_or_suite_changes_since_run":
                              git("diff", "--name-only", manifest["candidate"], "--",
                                  "hypothesis", "requirements", "tooling", "pyproject.toml", "build.sh",
                                  "fork_checks/test_correctness.py", "fork_checks/compare.py").decode().splitlines(),
                          "stale_views": [str(p.relative_to(ROOT)) for p, content in files.items()
                                          if p.read_bytes() != content.encode("utf-8")],
                          "missing_screenshots": missing}, indent=2))
    if missing and args.command != "orient":
        print("Missing screenshot evidence: " + ", ".join(missing))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        sys.exit(1)
