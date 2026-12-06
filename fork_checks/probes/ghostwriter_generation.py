"""Paired Ghostwriter generation timings; one case per fresh process."""
import argparse
import builtins
import cProfile
import hashlib
import json
import os
import platform
import pstats
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Literal


CASES = (
    "known_fuzz", "equivalence", "idempotence", "roundtrip",
    "literal", "callback_binding", "debug_label", "cleanup_literal",
)
PINS = {
    "baseline": "4667e406e2370db04d307f569294e02ed985a59b",
    "candidate": "f43fb15a0974dc5f5bcfc8c1ec891bd244e043cf",
}
ORDERS = (
    ("baseline", "candidate"), ("candidate", "baseline"),
    ("candidate", "baseline"), ("baseline", "candidate"),
)
WARMUP = 5
SAMPLES = 7
CALLS = 20
PROFILE_CALLS = 40


def increment(x: int) -> int:
    return x + 1


def increment_again(x: int) -> int:
    return 1 + x


def sort_values(xs: list[int]) -> list[int]:
    return sorted(xs)


def encode(s: str) -> bytes:
    return s.encode()


def decode(b: bytes) -> str:
    return b.decode()


def modes(mode: Literal["text", "binary", "lists()"]):
    return mode


def callback_target(callback=lambda text=1: text):
    return callback()


class DebugDefault:
    def __repr__(self):
        return 'lambda xs: f"{builtins.len(xs)=}"'

    def __call__(self, xs):
        return f"{builtins.len(xs)=}"


def debug_target(callback=DebugDefault()):
    return callback([0])


def cleanup_target(a=".filter(_can_hash)", b="lambda x: <unknown>)"):
    return a, b


def digest(source):
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def timed(call):
    start_wall, start_cpu = time.perf_counter_ns(), time.process_time_ns()
    value = call()
    return value, {
        "wall_ns": time.perf_counter_ns() - start_wall,
        "cpu_ns": time.process_time_ns() - start_cpu,
    }


def load_generator():
    import black
    import hypothesis
    from hypothesis.extra import ghostwriter

    for module in (hypothesis, ghostwriter, black):
        assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), module
    return hypothesis, black, ghostwriter


def worker(case, mode):
    (hypothesis, black, gw), imports = timed(load_generator)
    cases = {
        "known_fuzz": lambda: gw.fuzz(increment),
        "equivalence": lambda: gw.equivalent(increment, increment_again),
        "idempotence": lambda: gw.idempotent(sort_values),
        "roundtrip": lambda: gw.roundtrip(encode, decode),
        "literal": lambda: gw.fuzz(modes),
        "callback_binding": lambda: gw.fuzz(callback_target),
        "debug_label": lambda: gw.fuzz(debug_target),
        "cleanup_literal": lambda: gw.fuzz(cleanup_target),
    }
    generate = cases[case]

    def many(count):
        for _ in range(count):
            source = generate()
        return source

    first, cold = timed(generate)
    compile(first, "<generated>", "exec")
    many(WARMUP)
    report = {
        "case": case,
        "mode": mode,
        "pid": os.getpid(),
        "python": sys.version,
        "executable": sys.executable,
        "prefix": sys.prefix,
        "hypothesis": hypothesis.__version__,
        "hypothesis_file": hypothesis.__file__,
        "ghostwriter_file": gw.__file__,
        "black_file": black.__file__,
        "import": imports,
        "first_generation": cold,
        "source": first,
        "source_sha256": digest(first),
        "source_bytes": len(first.encode("utf-8")),
    }
    if mode == "timing":
        samples = []
        for _ in range(SAMPLES):
            last, measurement = timed(lambda: many(CALLS))
            samples.append({"calls": CALLS, **measurement})
        report["samples"] = samples
    else:
        profile = cProfile.Profile()
        last = profile.runcall(many, PROFILE_CALLS)
        stats = pstats.Stats(profile)
        report["profile_calls"] = PROFILE_CALLS
        report["profile_total_self_seconds"] = stats.total_tt
        report["functions"] = [
            {
                "function": list(key),
                "primitive_calls": cc,
                "total_calls": nc,
                "self_seconds": tt,
                "cumulative_seconds": ct,
                "callers": [
                    {"function": list(caller), "stats": value}
                    for caller, value in sorted(callers.items())
                ],
            }
            for key, (cc, nc, tt, ct, callers) in sorted(stats.stats.items())
        ]
    compile(last, "<generated>", "exec")
    report["last_source_sha256"] = digest(last)
    report["last_source_matches"] = last == first
    if last != first:
        report["last_source"] = last
    print(json.dumps(report, ensure_ascii=True, allow_nan=False))


def median_call_ns(row, clock="wall_ns"):
    return statistics.median(sample[clock] / sample["calls"] for sample in row["samples"])


def run(root, out):
    out.mkdir(parents=True, exist_ok=True)
    evidence = out / "measurements"
    evidence.mkdir()
    children = []
    env = dict(os.environ)
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    env.update(PYTHONHASHSEED="0", PYTHONNOUSERSITE="1")
    meta = {
        "pins": PINS,
        "cases": CASES,
        "orders": ORDERS,
        "warmup": WARMUP,
        "samples": SAMPLES,
        "calls_per_sample": CALLS,
        "profile_calls": PROFILE_CALLS,
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "affinity": sorted(os.sched_getaffinity(0)),
        "clock": str(time.get_clock_info("perf_counter")),
        "hash_seed": env["PYTHONHASHSEED"],
    }
    cpu = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    meta["cpu_model"] = next((s.partition(":")[2].strip() for s in cpu.splitlines()
                              if s.startswith("model name")), "unknown")
    (out / "experiment.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    for side in PINS:
        assert (out / f"{side}-revision.txt").read_text().strip() == PINS[side]

    def invoke(case, side, block, mode):
        path = evidence / f"{mode}-{block}-{case}-{side}.json"
        log = path.with_suffix(".stderr")
        cmd = [str(root / f"{side}-env/bin/python"), "-B", str(Path(__file__).resolve()),
               "worker", case, mode]
        start = time.perf_counter_ns()
        with path.open("wb") as stdout, log.open("wb") as stderr:
            p = subprocess.run(cmd, cwd=root, env=env, stdout=stdout, stderr=stderr)
        elapsed = time.perf_counter_ns() - start
        record = {"case": case, "side": side, "block": block, "mode": mode,
                  "process_wall_ns": elapsed, "exit": p.returncode, "path": path.name}
        children.append(record)
        (out / "processes.json").write_text(json.dumps(children, indent=2) + "\n",
                                            encoding="utf-8")
        if p.returncode:
            raise RuntimeError(f"{path.name} failed: {p.returncode}; see {log.name}")
        row = json.loads(path.read_bytes())
        assert row["case"] == case and row["mode"] == mode
        assert row["prefix"] == str(root / f"{side}-env"), row["prefix"]
        if mode == "timing":
            assert len(row["samples"]) == SAMPLES
            assert all(s["calls"] == CALLS and s["wall_ns"] > 0 and s["cpu_ns"] > 0
                       for s in row["samples"])
        return row, elapsed

    observations = {}
    for block, order in enumerate(ORDERS):
        for case in CASES[block:] + CASES[:block]:
            for side in order:
                observations[(block, case, side)] = invoke(case, side, block, "timing")

    pairs = []
    for block, order in enumerate(ORDERS):
        for case in CASES:
            a, aw = observations[block, case, "baseline"]
            b, bw = observations[block, case, "candidate"]
            pairs.append({
                "block": block, "case": case, "order": order,
                "baseline_wall_ns": median_call_ns(a),
                "candidate_wall_ns": median_call_ns(b),
                "wall_ratio": median_call_ns(b) / median_call_ns(a),
                "cpu_ratio": median_call_ns(b, "cpu_ns") / median_call_ns(a, "cpu_ns"),
                "import_wall_ratio": b["import"]["wall_ns"] / a["import"]["wall_ns"],
                "first_wall_ratio": b["first_generation"]["wall_ns"] / a["first_generation"]["wall_ns"],
                "process_wall_ratio": bw / aw,
                "source_matches_across_sides": a["source_sha256"] == b["source_sha256"],
                "stable_within_sides": a["last_source_matches"] and b["last_source_matches"],
            })
    summary = {}
    for case in CASES:
        rows = [row for row in pairs if row["case"] == case]
        summary[case] = {
            "median_wall_ratio": statistics.median(r["wall_ratio"] for r in rows),
            "median_cpu_ratio": statistics.median(r["cpu_ratio"] for r in rows),
            "baseline_first_median_wall_ratio": statistics.median(
                r["wall_ratio"] for r in rows if r["order"][0] == "baseline"),
            "candidate_first_median_wall_ratio": statistics.median(
                r["wall_ratio"] for r in rows if r["order"][0] == "candidate"),
            "min_wall_ratio": min(r["wall_ratio"] for r in rows),
            "max_wall_ratio": max(r["wall_ratio"] for r in rows),
            "median_first_generation_ratio": statistics.median(r["first_wall_ratio"] for r in rows),
            "median_import_ratio": statistics.median(r["import_wall_ratio"] for r in rows),
            "source_matches_all_pairs": all(r["source_matches_across_sides"] for r in rows),
            "stable_within_all_pairs": all(r["stable_within_sides"] for r in rows),
        }
    (out / "paired-timings.json").write_text(
        json.dumps({"pairs": pairs, "summary": summary}, indent=2) + "\n", encoding="utf-8")
    # Separate processes; profiling never enters the timing samples.
    for index, case in enumerate(CASES):
        for side in ORDERS[index % 2]:
            invoke(case, side, 0, "profile")
    assert len(children) == len(CASES) * 2 * (len(ORDERS) + 1)
    print("| Case | Wall ratio | CPU ratio | A first | B first |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for case, row in summary.items():
        print(f"| {case} | {row['median_wall_ratio']:.3f} | {row['median_cpu_ratio']:.3f} | "
              f"{row['baseline_first_median_wall_ratio']:.3f} | {row['candidate_first_median_wall_ratio']:.3f} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    child = sub.add_parser("worker")
    child.add_argument("case", choices=CASES)
    child.add_argument("mode", choices=("timing", "profile"))
    parent = sub.add_parser("run")
    parent.add_argument("root", type=Path)
    parent.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.command == "worker":
        worker(args.case, args.mode)
    else:
        run(args.root.resolve(), args.out.resolve())
