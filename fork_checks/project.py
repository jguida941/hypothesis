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
        "fork_checks/WORKFLOW.md", "fork_checks/UPSTREAM.md")
STATUSES = {"PASS", "FAIL", "SKIP", "ERROR"}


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


def validate_run(manifest, reports, registry, suite):
    require(manifest["schema"] == 1, "Unsupported run schema")
    number(manifest["run"])
    for key in ("baseline", "candidate"):
        sha(manifest[key], 40)
    require(manifest["baseline"] != manifest["candidate"], "Identical revisions")
    require(digest(suite) == sha(manifest["suite_sha256"], 64), "Suite digest mismatch")
    expected = names(suite)
    require(expected and expected <= registry.keys(), "Missing case registry entries")
    versions = set()
    jobs = set()
    artifacts = set()
    require(len(manifest["reports"]) == len(reports) >= 2, "Incomplete report matrix")
    for entry, raw in zip(manifest["reports"], reports):
        version = entry["version"]
        require(re.fullmatch(r"3\.\d+", version) and version not in versions,
                "Duplicate or invalid interpreter")
        versions.add(version)
        require(entry["file"] == f"python-{version}.json", "Unexpected report filename")
        job, artifact = number(entry["job"]), number(entry["artifact"])
        require(job not in jobs and artifact not in artifacts, "Duplicate job or artifact")
        jobs.add(job)
        artifacts.add(artifact)
        require(digest(raw) == sha(entry["sha256"], 64), "Report digest mismatch")
        report = json.loads(raw, object_pairs_hook=unique)
        require(report["python"].startswith(version + "."), "Interpreter mismatch")
        require(report["suite_sha256"] == manifest["suite_sha256"], "Wrong suite")
        for side in ("baseline", "candidate"):
            value = report[side]
            require(value["revision"] == manifest[side] and value["complete"] is True,
                    f"{side}: wrong revision or incomplete run")
            require(set(value["tests"]) == expected, "Case inventory mismatch")
            for test in value["tests"].values():
                require(test["status"] in STATUSES and isinstance(test["message"], str),
                        "Invalid outcome")
    require({"3.12", "3.14"} <= versions, "Missing required interpreter")
    return expected


def current():
    state = load(FORK / "state.json")
    require(state["schema"] == 1 and type(state["revision"]) is int, "Invalid state")
    require(type(state["selected_issue"]) is int and state["selected_issue"] > 0
            and type(state["next_issue"]) is int and state["next_issue"] > 0
            and isinstance(state["next_action"], str) and state["next_action"].strip(),
            "Invalid work selection")
    registry = load(FORK / "cases.json")
    check_current_cases(registry, (FORK / "test_correctness.py").read_bytes())
    for name, row in registry.items():
        require(name.startswith("test_") and row["role"] in {"defect", "control"},
                "Invalid case registry entry")
        issue = row["issue"]
        require((type(issue) is int and issue > 0) or
                (isinstance(issue, str) and issue.startswith(
                    "https://github.com/HypothesisWorks/hypothesis/issues/")),
                "Invalid issue owner")
    run = number(state["comparison_run"])
    folder = RECORDS / run
    manifest = load(folder / "run.json")
    require(manifest["run"] == run, "Run directory mismatch")
    reports = []
    for entry in manifest["reports"]:
        require(re.fullmatch(r"3\.\d+", entry["version"]) and
                entry["file"] == f"python-{entry['version']}.json", "Invalid report path")
        reports.append((folder / entry["file"]).read_bytes())
    # Resolve exact Git objects, not current working tree source.
    for side in ("baseline", "candidate"):
        revision = sha(manifest[side], 40)
        require(git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
                == revision, "Revision unavailable")
    suite = git("show", manifest["candidate"] + ":fork_checks/test_correctness.py")
    expected = validate_run(manifest, reports, registry, suite)
    return state, registry, manifest, [json.loads(raw) for raw in reports], expected


def render_comparison(data):
    _, registry, m, reports, expected = data
    run = m["run"]
    actions = REPO + "/actions/runs/" + run
    entries = m["reports"]
    lines = ["<!-- Generated by fork_checks/project.py render. Do not edit. -->",
             "# Upstream versus fork", "",
             "Observed outcomes, not defect acceptance. See [mission](MISSION.md), "
             "[process](fork_checks/WORKFLOW.md), and the owning issues.", "",
             f"Run: [{run}]({actions})",
             f"Baseline: [\x60{m['baseline'][:8]}\x60]({REPO}/commit/{m['baseline']})",
             f"Candidate: [\x60{m['candidate'][:8]}\x60]({REPO}/commit/{m['candidate']})",
             f"Suite SHA-256: \x60{m['suite_sha256']}\x60", "",
             "| Interpreter | Evidence | FAIL/PASS defects | PASS/PASS controls | PASS/FAIL | FAIL/FAIL | Other |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for entry, report in zip(entries, reports):
        counts = [0] * 5
        for name in expected:
            pair = (report["baseline"]["tests"][name]["status"],
                    report["candidate"]["tests"][name]["status"])
            role = registry[name]["role"]
            if pair == ("FAIL", "PASS") and role == "defect":
                counts[0] += 1
            elif pair == ("PASS", "PASS") and role == "control":
                counts[1] += 1
            elif pair == ("PASS", "FAIL"):
                counts[2] += 1
            elif pair == ("FAIL", "FAIL"):
                counts[3] += 1
            else:
                counts[4] += 1
        counts_text = " | ".join(map(str, counts))
        lines.append(f"| {entry['version']} | [report](fork_checks/records/comparisons/"
                     f"{run}/{entry['file']}) / [job]({actions}/job/{entry['job']}) | {counts_text} |")
    lines += ["", "| Check | Owner | Role | " +
              " | ".join(e["version"] + " upstream / fork" for e in entries) + " |",
              "| --- | --- | --- | " + " | ".join("---" for _ in entries) + " |"]
    for name in sorted(registry):
        row = registry[name]
        owner = (f"[#{row['issue']}]({REPO}/issues/{row['issue']})"
                 if isinstance(row["issue"], int) else f"[upstream]({row['issue']})")
        pairs = " | ".join(
            r["baseline"]["tests"][name]["status"] + " / " + r["candidate"]["tests"][name]["status"]
            if name in expected else "NOT OBSERVED / NOT OBSERVED" for r in reports)
        lines.append(f"| \x60{name}\x60 | {owner} | {row['role']} | {pairs} |")
    lines += ["", "NOT OBSERVED means the registered check was not part of the selected historical suite.", "", "## Reproduce this checkpoint", "", "\x60\x60\x60sh",
              f"git checkout --detach {m['candidate']}",
              f"python fork_checks/compare.py --baseline {m['baseline']} "
              f"--candidate {m['candidate']} --output ../comparison", "\x60\x60\x60", "",
              "Repeat separately on the recorded interpreters. The run artifacts contain original "
              "build logs, JUnit and runtime records. The retained reports preserve the producer's messages.",
              "", "## History", "",
              "- [First blocked run](https://github.com/jguida941/hypothesis/actions/runs/47588698220): "
              "package builds failed before test execution. See [#12](https://github.com/jguida941/hypothesis/issues/12).",
              "- [All recorded completed runs](fork_checks/records/comparisons/): immutable report directories. "
              "The selected run is in [state.json](fork_checks/state.json).", ""]
    return "\n".join(lines)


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
            lines += [f"[![{row['title']}](records/upstream/{filename})]({row['source']})", ""]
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
    registry = load(FORK / "cases.json")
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
    for command in ("orient", "render", "check"):
        p = sub.add_parser(command)
        if command == "check":
            p.add_argument("--allow-missing-screenshots", action="store_true")
    p = sub.add_parser("record")
    p.add_argument("--run", required=True)
    p.add_argument("--baseline", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--report", action="append", nargs=4, required=True,
                   metavar=("VERSION", "JOB", "ARTIFACT", "JSON"))
    args = parser.parse_args()
    if args.command == "record":
        record(args)
        return 0
    data = current()
    files, missing = projections(data)
    if args.command == "render":
        for path, content in files.items():
            path.write_bytes(content.encode("utf-8"))
    elif args.command == "check":
        check_projections(files)
        for name in DOCS:
            prose = (ROOT / name).read_text(encoding="utf-8")
            require("\u2014" not in prose, f"Em dash in maintained prose: {name}")
            for target in re.findall(r"\]\(([^)\s]+)\)", prose):
                target = target.split("#", 1)[0]
                if target and "://" not in target:
                    require((ROOT / name).parent.joinpath(target).exists(),
                            f"Missing local link in {name}: {target}")
        if missing and not args.allow_missing_screenshots:
            print("BLOCKED: original screenshots missing: " + ", ".join(missing))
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
        print("Missing originals: " + ", ".join(missing))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        sys.exit(1)
