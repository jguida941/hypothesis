"""Build two pinned revisions and run exactly the same correctness suite.

Requires Git, a supported Python, network access for dependencies, and Rust
for the native Hypothesis extension. A successful runner exit means evidence
collection completed, not that either implementation is fully correct.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv
import xml.etree.ElementTree as ET


def capture(args, cwd, env):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True).strip()


def run(args, cwd, env, log, allowed=(0,)):
    with log.open("w", encoding="utf-8") as stream:
        result = subprocess.run(
            args, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT,
            check=False,
        )
    if result.returncode not in allowed:
        raise RuntimeError(f"exit {result.returncode}; see {log}")
    return result.returncode


def environment(path):
    venv.EnvBuilder(with_pip=True).create(path)
    return str(path / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))


def parse_cases(xml, names):
    outcomes = {}
    for case in ET.parse(xml).iter("testcase"):
        name = case.attrib["name"]
        if name not in names or name in outcomes:
            raise RuntimeError(f"Unexpected or duplicate test case: {name}")
        status = "PASS"
        message = ""
        for tag, label in (("error", "ERROR"), ("failure", "FAIL"), ("skipped", "SKIP")):
            child = case.find(tag)
            if child is not None:
                status = label
                message = child.get("message", "")[:1000]
                break
        outcomes[name] = {"status": status, "message": message}
    if set(outcomes) != set(names):
        raise RuntimeError(f"Missing test cases: {sorted(set(names) - set(outcomes))}")
    return outcomes


def compare_side(root, revision, label, scratch, output, lock, suite, names, env):
    worktree = scratch / f"tree-{label}"
    outcome = {"revision": revision, "complete": False, "tests": {}}
    added = False
    try:
        run(
            ["git", "worktree", "add", "--detach", str(worktree), revision],
            root, env, output / f"{label}-checkout.log",
        )
        added = True
        if capture(["git", "rev-parse", "HEAD"], worktree, env) != revision:
            raise RuntimeError("checkout revision mismatch")
        venv_path = scratch / f"venv-{label}"
        python = environment(venv_path)
        # The maturin build backend launches its executable by name.
        # With --no-build-isolation it must be on the subprocess PATH.
        env = dict(
            env,
            PATH=str(Path(python).parent) + os.pathsep + env.get("PATH", os.defpath),
            VIRTUAL_ENV=str(venv_path),
        )
        run(
            [python, "-m", "pip", "install", "-r", str(lock)],
            output, env, output / f"{label}-dependencies.log",
        )
        run(
            [python, "-m", "pip", "install", "--no-deps", "--no-build-isolation",
             str(worktree / "hypothesis")],
            output, env, output / f"{label}-build.log",
        )
        run(
            [python, "-c",
             "import hypothesis, sys; print(sys.version); "
             "print(hypothesis.__version__); print(hypothesis.__file__)"],
            output, env, output / f"{label}-runtime.log",
        )
        run(
            [python, "-m", "pip", "freeze"],
            output, env, output / f"{label}-freeze.txt",
        )
        xml = output / f"{label}.xml"
        outcome["pytest_exit"] = run(
            [python, "-m", "pytest", "-q", "-c", str(output / "pytest.ini"),
             "--junitxml", str(xml), str(suite)],
            suite.parent, env, output / f"{label}-pytest.log", allowed=(0, 1),
        )
        outcome["tests"] = parse_cases(xml, names)
        outcome["complete"] = True
    except Exception as exc:
        outcome["blocker"] = str(exc)
    finally:
        if added:
            cleanup = subprocess.run(
                ["git", "worktree", "remove", "--force", str(worktree)],
                cwd=root, env=env, capture_output=True, text=True, check=False,
            )
            if cleanup.returncode:
                outcome["cleanup_warning"] = cleanup.stderr.strip()
    return outcome


def write_report(output, report, names):
    (output / "comparison.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Hypothesis correctness comparison", "",
        f"Baseline: `{report['baseline']['revision']}`  ",
        f"Candidate: `{report['candidate']['revision']}`  ",
        f"Interpreter: `{report['python']}`  ",
        f"Suite SHA-256: `{report['suite_sha256']}`", "",
        "| Test | Upstream | Fork | Observation |",
        "| --- | --- | --- | --- |",
    ]
    for name in names:
        left, right = [
            report[label]["tests"].get(name, {}).get("status", "NOT RUN")
            for label in ("baseline", "candidate")
        ]
        if (left, right) == ("FAIL", "PASS"):
            observation = "Behavioral difference; review upstream failure"
        elif (left, right) == ("PASS", "FAIL"):
            observation = "Possible regression"
        elif (left, right) == ("FAIL", "FAIL"):
            observation = "Fails in both"
        elif (left, right) == ("PASS", "PASS"):
            observation = "Passes in both"
        else:
            observation = "Not a qualified difference"
        lines.append(f"| {name} | {left} | {right} | {observation} |")
    lines += ["", "Inspect the JUnit and pytest logs to confirm the precise failure.",
              "A FAIL/PASS pair alone does not establish that the original defect was the cause."]
    for label in ("baseline", "candidate"):
        side = report[label]
        if "blocker" in side:
            lines.append(f"\n**{label} blocked:** {side['blocker']}")
        if "cleanup_warning" in side:
            lines.append(f"\n**{label} cleanup warning:** {side['cleanup_warning']}")
    markdown = "\n".join(lines) + "\n"
    (output / "comparison.md").write_text(markdown, encoding="utf-8")
    print(markdown)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    env = os.environ.copy()
    for name in ("PYTHONPATH", "PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        env.pop(name, None)
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    root = Path(capture(["git", "rev-parse", "--show-toplevel"], Path.cwd(), env))
    revisions = {
        label: capture(["git", "rev-parse", "--verify", f"{ref}^{{commit}}"], root, env)
        for label, ref in (("baseline", args.baseline), ("candidate", args.candidate))
    }
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    suite_dir = output / "suite"
    suite_dir.mkdir()
    suite = suite_dir / "test_correctness.py"
    suite.write_bytes(Path(__file__).with_name("test_correctness.py").read_bytes())
    names = sorted(
        node.name for node in ast.parse(suite.read_text(encoding="utf-8")).body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    )
    (output / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    report = {
        "python": sys.version.splitlines()[0],
        "suite_sha256": hashlib.sha256(suite.read_bytes()).hexdigest(),
        **{
            label: {"revision": revision, "complete": False, "tests": {}}
            for label, revision in revisions.items()
        },
    }
    with tempfile.TemporaryDirectory(prefix="hypothesis-comparison-") as temporary:
        scratch = Path(temporary)
        lock = output / "common-dependencies.txt"
        try:
            python = environment(scratch / "common")
            run(
                [python, "-m", "pip", "install", "pytest", "black",
                 "sortedcontainers>=2.1,<3", "maturin>=1.9.4,<2"],
                output, env, output / "common-dependencies.log",
            )
            run([python, "-m", "pip", "freeze"], output, env, lock)
        except Exception as exc:
            for label in revisions:
                report[label]["blocker"] = f"common dependency setup: {exc}"
        else:
            for label, revision in revisions.items():
                report[label] = compare_side(
                    root, revision, label, scratch, output, lock, suite, names, env
                )
    write_report(output, report, names)
    return 0 if all(report[label]["complete"] for label in revisions) else 2


if __name__ == "__main__":
    sys.exit(main())
