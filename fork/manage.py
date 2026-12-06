"""Offline fork organization: retain observations, render views, check, orient.

No operation selects work, contacts GitHub, executes Hypothesis, or grants acceptance.
Python 3.11+; stdlib only. Run from the repository root.
"""
import argparse
import ast
import io
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tomllib
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RUNS = Path("fork/records/runs")
UPSTREAM = Path("fork/records/upstream")
VIEWS = (Path("CORRECTNESS_LOG.md"), UPSTREAM / "SCREENSHOTS.md")
REPO = "https://github.com/jguida941/hypothesis"
STATUSES = {"PASS", "FAIL", "ERROR", "SKIP"}
HEX = re.compile(r"[0-9a-f]{40}")
SHA = re.compile(r"[0-9a-f]{64}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fields(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), f"Invalid {label} fields")


def positive(value):
    return type(value) is int and value > 0


def text(value):
    return isinstance(value, str) and bool(value.strip())


def read(root, path):
    p = root / path
    require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()), f"Missing or unsafe file: {path}")
    return p.read_bytes()


def work(root):
    w = tomllib.loads(read(root, "fork/work.toml").decode())
    fields(w, ("schema", "revision", "selected_issue", "queue", "comparison_run", "next_action"), "work register")
    require(w["schema"] == "fork.work/v1" and all(positive(w[k]) for k in ("revision", "selected_issue", "comparison_run")), "Invalid work identity")
    q = w["queue"]
    require(type(q) is list and all(positive(n) for n in q) and len(set(q)) == len(q) and w["selected_issue"] not in q, "Invalid work queue")
    require(text(w["next_action"]) and "\n" not in w["next_action"], "Invalid next action")
    return w


def catalog(root):
    c = tomllib.loads(read(root, "fork/cases.toml").decode())
    fields(c, ("schema", "cases"), "case catalog")
    require(c["schema"] == "fork.cases/v1" and type(c["cases"]) is dict, "Invalid case catalog")
    for name, item in c["cases"].items():
        fields(item, ("repository", "issue", "role"), name)
        require(re.fullmatch(r"test_\w+", name) and item["repository"] in {"fork", "upstream"} and item["role"] in {"defect", "control"} and positive(item["issue"]), f"Invalid case: {name}")
    return c["cases"]


def suite_names(raw):
    names = [n.name for n in ast.parse(raw).body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
    require(names and len(names) == len(set(names)), "Empty or duplicate suite test names")
    return set(names)


def validate(manifest, suite, reports, cases):
    fields(manifest, ("schema", "run", "jobs"), "run manifest")
    require(manifest["schema"] == "fork.run/v1" and positive(manifest["run"]), "Invalid run identity")
    jobs = manifest["jobs"]
    require(type(jobs) is dict and set(jobs) == {"3.12", "3.14"} and set(reports) == set(jobs), "Expected both interpreter reports")
    names = suite_names(suite)
    require(names <= cases.keys(), "Suite contains unregistered tests")
    revisions = set()
    job_ids, artifacts, decoded = set(), set(), {}
    for version, meta in sorted(jobs.items()):
        fields(meta, ("job", "artifact", "archive_sha256", "report_sha256"), "job metadata")
        require(positive(meta["job"]) and positive(meta["artifact"]) and meta["job"] not in job_ids and meta["artifact"] not in artifacts, "Invalid or duplicate job/artifact identity")
        job_ids.add(meta["job"]); artifacts.add(meta["artifact"])
        require(isinstance(meta["archive_sha256"], str) and SHA.fullmatch(meta["archive_sha256"]) and meta["report_sha256"] == digest(reports[version]), "Report digest mismatch")
        report = decode(reports[version])
        fields(report, ("python", "suite_sha256", "baseline", "candidate"), "comparison report")
        require(isinstance(report["python"], str) and report["python"].startswith(version + ".") and report["suite_sha256"] == digest(suite), "Interpreter or suite identity mismatch")
        pair = []
        for side in ("baseline", "candidate"):
            obj = report[side]
            require(type(obj) is dict and set(obj) <= {"revision", "complete", "tests", "pytest_exit", "blocker", "cleanup_warning"} and {"revision", "complete", "tests"} <= set(obj), "Invalid side fields")
            require(isinstance(obj["revision"], str) and HEX.fullmatch(obj["revision"]) and type(obj["complete"]) is bool and type(obj["tests"]) is dict, "Invalid side identity")
            pair.append(obj["revision"])
            if obj["complete"]:
                require("blocker" not in obj and set(obj["tests"]) == names and type(obj.get("pytest_exit")) is int and obj["pytest_exit"] in (0, 1), "Incomplete or inconsistent completed report")
                for value in obj["tests"].values():
                    fields(value, ("status", "message"), "test outcome")
                    require(isinstance(value["status"], str) and value["status"] in STATUSES and isinstance(value["message"], str), "Invalid test outcome")
                require(obj["pytest_exit"] == int(any(v["status"] in {"FAIL", "ERROR"} for v in obj["tests"].values())), "Pytest exit disagrees with outcomes")
            else:
                require(not obj["tests"] and text(obj.get("blocker")), "Incomplete report must retain blocker, not partial outcomes")
        revisions.add(tuple(pair)); decoded[version] = report
    require(len(revisions) == 1, "Cross-interpreter revision mismatch")
    baseline, candidate = revisions.pop()
    return baseline, candidate, names, decoded


def unpack(archive):
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "Duplicate archive member")
        return z.read("suite/test_correctness.py"), z.read("comparison.json")


def load_run(root, run, cases):
    path = RUNS / str(run)
    m = decode(read(root, path / "manifest.json"))
    require(type(m) is dict and m.get("run") == run, "Run path does not match manifest")
    suite, reports = None, {}
    for v in ("3.12", "3.14"):
        archive = read(root, path / f"python-{v}.zip")
        require(digest(archive) == m["jobs"][v]["archive_sha256"], "Archive digest mismatch")
        raw, reports[v] = unpack(archive)
        require(suite is None or raw == suite, "Different suites in artifacts")
        suite = raw
    return m, suite, validate(m, suite, reports, cases)


def capture(root, args):
    require(positive(args.run), "Invalid run number")
    path = root / RUNS / str(args.run)
    require(not path.exists(), "Historical records are immutable; run already exists")
    m = {"schema": "fork.run/v1", "run": args.run, "jobs": {}}
    reports, archives, suite = {}, {}, None
    for v, job, artifact, filename in args.job:
        require(v not in reports and v in {"3.12", "3.14"}, "Duplicate or unsupported interpreter")
        archive = Path(filename).read_bytes()
        raw, report = unpack(archive)
        require(suite is None or raw == suite, "Different suites in artifacts")
        suite = raw
        reports[v] = report
        archives[v] = archive
        m["jobs"][v] = {"job": int(job), "artifact": int(artifact), "archive_sha256": digest(archive), "report_sha256": digest(report)}
    validate(m, suite or b"", reports, catalog(root))
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        target = Path(staging) / "record"
        target.mkdir()
        (target / "manifest.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
        for v, raw in archives.items():
            (target / f"python-{v}.zip").write_bytes(raw)
        require(not path.exists(), "Historical run appeared during capture")
        target.rename(path)
    print(f"Retained declared run {args.run}; selection unchanged. Verify provider identity separately.")


def screenshot_rows(root):
    m = decode(read(root, UPSTREAM / "screenshots.json"))
    fields(m, ("schema", "images"), "screenshot manifest")
    require(m["schema"] == "fork.screenshots/v1" and type(m["images"]) is list and m["images"], "Invalid screenshot manifest")
    seen, rows = set(), []
    for item in m["images"]:
        fields(item, ("file", "source", "sha256", "size"), "screenshot")
        filename = item["file"]
        require(isinstance(filename, str) and re.fullmatch(r"pr-\d+\.png", filename) and filename not in seen and isinstance(item["sha256"], str) and SHA.fullmatch(item["sha256"]) and positive(item["size"]) and isinstance(item["source"], str) and re.fullmatch(r"https://github\.com/HypothesisWorks/hypothesis/pull/\d+#issuecomment-\d+", item["source"]), "Invalid screenshot identity")
        seen.add(filename)
        p = root / UPSTREAM / filename
        present = p.exists() or p.is_symlink()
        if present:
            raw = read(root, UPSTREAM / filename)
            require(raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) == item["size"] and digest(raw) == item["sha256"], f"Screenshot bytes differ: {filename}")
        rows.append((item, present))
    return rows


def import_screenshots(root, filename):
    rows = screenshot_rows(root)
    pending = []
    with zipfile.ZipFile(filename) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "Duplicate archive member")
        for item, present in rows:
            path = UPSTREAM / item["file"]
            raw = z.read(str(path))
            require(raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) == item["size"] and digest(raw) == item["sha256"], f"Screenshot bytes differ: {path}")
            if not present:
                pending.append((root / path, raw))
    for path, raw in pending:
        with path.open("xb") as f:
            f.write(raw)
    print(f"Imported {len(pending)} original screenshots; run render, then check.")


def views(root):
    w, cases = work(root), catalog(root)
    m, suite, (baseline, candidate, names, reports) = load_run(root, w["comparison_run"], cases)
    path = RUNS / str(m["run"])
    lines = ["# Correctness comparison", "", "<!-- Generated by python fork/manage.py render. Do not edit. -->", "", f"Observed [run {m['run']}]({REPO}/actions/runs/{m['run']}). Results apply only to the recorded revisions and suite.", "", f"- Upstream: [{baseline[:8]}](https://github.com/HypothesisWorks/hypothesis/commit/{baseline})", f"- Fork: [{candidate[:8]}]({REPO}/commit/{candidate})", f"- Suite SHA-256: `{digest(suite)}`", f"- [Run manifest]({path}/manifest.json); original archives: [Python 3.12]({path}/python-3.12.zip), [Python 3.14]({path}/python-3.14.zip)", "", "| Interpreter | Job | Artifact | FAIL/PASS | PASS/PASS | PASS/FAIL | FAIL/FAIL | Other |", "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    def pair(report, name):
        return tuple(report[s]["tests"].get(name, {}).get("status", "NOT RUN") for s in ("baseline", "candidate"))
    for version, report in sorted(reports.items()):
        p = [pair(report, name) for name in names]
        counts = [p.count(x) for x in (("FAIL", "PASS"), ("PASS", "PASS"), ("PASS", "FAIL"), ("FAIL", "FAIL"))]
        meta = m["jobs"][version]
        lines.append(f"| {report['python'].split()[0]} | [{meta['job']}]({REPO}/actions/runs/{m['run']}/job/{meta['job']}) | [{meta['artifact']}]({REPO}/actions/runs/{m['run']}/artifacts/{meta['artifact']}) | " + " | ".join(map(str, counts + [len(p) - sum(counts)])) + " |")
    lines += ["", "| Case | Owner | Role | 3.12 upstream / fork | 3.14 upstream / fork |", "| --- | --- | --- | --- | --- |"]
    for name in sorted(names):
        c = cases[name]
        owner = f"https://github.com/HypothesisWorks/hypothesis/issues/{c['issue']}" if c["repository"] == "upstream" else f"{REPO}/issues/{c['issue']}"
        lines.append(f"| `{name}` | [#{c['issue']}]({owner}) | {c['role']} | " + " | ".join(" / ".join(pair(reports[v], name)) for v in ("3.12", "3.14")) + " |")
    for v, report in sorted(reports.items()):
        for side in ("baseline", "candidate"):
            if not report[side]["complete"]:
                lines += ["", f"{v} {side} blocked: see retained report (`{path}/python-{v}.zip`)."]
    lines += ["", "FAIL/PASS is a candidate improvement, not acceptance. Confirm the recorded failure cause, controls and native compatibility. SKIP, ERROR and NOT RUN do not establish a correction. See [qualification](https://github.com/jguida941/hypothesis/issues/13) and [development](fork/AUTHORITY.md).", ""]
    rows = screenshot_rows(root)
    images = ["# Original upstream screenshots", "", "<!-- Generated by python fork/manage.py render. Do not edit. -->", "", "The source comments are canonical. The PNGs are the original supplied captures; their digests are in [the manifest](screenshots.json).", ""]
    for item, present in rows:
        name, url = item["file"], item["source"]
        images += [f"## {name}", "", f"[Original comment]({url})", "", f"[![Original screenshot]({name})]({url})" if present else f"**Pending publication:** `{name}` is not present. No replacement illustration is used.", ""]
    return {VIEWS[0]: ("\n".join(lines)).encode(), VIEWS[1]: ("\n".join(images)).encode()}, (baseline, candidate, suite, rows)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)


def check(root, allow_missing=False):
    generated, (baseline, candidate, suite, rows) = views(root)
    for path, data in generated.items():
        require(read(root, path) == data, f"Stale projection: {path}; run render")
    require(suite_names(read(root, "fork_checks/test_correctness.py")) <= catalog(root).keys(), "Current suite contains unregistered tests")
    require(git(root, "cat-file", "-t", baseline).strip() == b"commit", "Baseline commit unavailable")
    require(git(root, "show", f"{candidate}:fork_checks/test_correctness.py") == suite, "Archived suite does not match tested candidate commit")
    require(allow_missing or all(present for _, present in rows), "Original screenshots missing; import before acceptance")
    print("Projection and source identity checks passed; no semantic acceptance granted." + (" Missing screenshots allowed for diagnostics." if allow_missing else ""))


def orient(root):
    branch = git(root, "branch", "--show-current").decode().strip() or "(detached)"
    head = git(root, "rev-parse", "HEAD").decode().strip()
    dirty = git(root, "status", "--porcelain").decode()
    print(f"Branch: {branch}\nHEAD: {head}\nWorktree: {'dirty' if dirty else 'clean'}")
    if dirty:
        print(dirty.rstrip())
    w = work(root)
    _, (baseline, candidate, suite, rows) = views(root)
    print(f"Selected issue: {REPO}/issues/{w['selected_issue']}\nQueue: {w['queue']}\nNext: {w['next_action']}\nRecorded run: {w['comparison_run']}")
    try:
        local_master = git(root, "rev-parse", "refs/heads/master").decode().strip()
        matches = git(root, "rev-parse", f"{candidate}:hypothesis") == git(root, "rev-parse", "HEAD:hypothesis") and digest(read(root, "fork_checks/test_correctness.py")) == digest(suite) and not git(root, "status", "--porcelain", "--", "hypothesis", "fork_checks/test_correctness.py")
        print(f"Local master equals recorded baseline: {local_master == baseline}\nProduct tree and suite match recorded candidate: {matches}")
    except (ValueError, subprocess.CalledProcessError):
        print("Currentness comparison unavailable; fetch missing Git objects explicitly.")
    print(f"Screenshots present: {sum(p for _, p in rows)}/{len(rows)}\nRead the owning issue and original evidence; no acceptance or authorization inferred.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("orient")
    sub.add_parser("render")
    p = sub.add_parser("check"); p.add_argument("--allow-missing-screenshots", action="store_true")
    p = sub.add_parser("capture"); p.add_argument("--run", type=int, required=True); p.add_argument("--job", nargs=4, action="append", required=True, metavar=("PYTHON", "JOB", "ARTIFACT", "ZIP"))
    p = sub.add_parser("import-screenshots"); p.add_argument("zip")
    args = parser.parse_args()
    try:
        if args.command == "orient":
            orient(ROOT)
        elif args.command == "render":
            generated, _ = views(ROOT)
            for path, raw in generated.items():
                (ROOT / path).write_bytes(raw)
        elif args.command == "check":
            check(ROOT, args.allow_missing_screenshots)
        elif args.command == "capture":
            capture(ROOT, args)
        else:
            import_screenshots(ROOT, args.zip)
    except (OSError, ValueError, KeyError, TypeError, EOFError, SyntaxError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Refused: {exc}\n")


if __name__ == "__main__":
    main()
