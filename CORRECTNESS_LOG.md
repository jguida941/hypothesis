# Upstream versus fork: correctness comparison

The independent fork tracks upstream Hypothesis and addresses reproducible correctness defects. Upstream [declined further Ghostwriter patches on December 5, 2026](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628).

The [fork issue tracker](https://github.com/jguida941/hypothesis/issues) owns defect reports, reproduction instructions, repair scope, remaining work, and acceptance decisions. This document is the index of observed comparative test results, not a second backlog. The [comparison suite](fork_checks/test_correctness.py) defines executable checks; the [runner](fork_checks/compare.py) collects evidence.

## Current comparison checkpoint

| Role | Revision / evidence |
| --- | --- |
| Upstream baseline (fork `master`) | [4667e406](https://github.com/HypothesisWorks/hypothesis/commit/4667e406e2370db04d307f569294e02ed985a59b) |
| Integrated Hypothesis source | [572f8323](https://github.com/jguida941/hypothesis/commit/572f8323dbffc36d5ad94b084b97f78ff9eb621c) |
| Tested checkout in first workflow | [2f7c2ca4](https://github.com/jguida941/hypothesis/commit/2f7c2ca40c7ca455078209e59538a052be4e00f4) (comparison infrastructure added; same integrated Hypothesis source) |
| Repair integration | [Fork PR #1](https://github.com/jguida941/hypothesis/pull/1), five original repair PRs, no Git conflicts |
| Source comparison | [4667e406...572f8323](https://github.com/jguida941/hypothesis/compare/4667e406e2370db04d307f569294e02ed985a59b...572f8323dbffc36d5ad94b084b97f78ff9eb621c) |
| Latest comparison evidence | [Run 47588698220](https://github.com/jguida941/hypothesis/actions/runs/47588698220), Python 3.12 and 3.14 |
| Qualification | **Blocked before tests:** [#12](https://github.com/jguida941/hypothesis/issues/12) |

The first workflow completed but both revisions failed during package builds on both interpreters. All 13 original cases were reported as NOT RUN. Both retained artifacts show `FileNotFoundError: [Errno 2] No such file or directory: 'maturin'` during metadata generation, despite `maturin==1.16.0` in each common dependency lock. The runner now supplies each virtual environment's executable directory on the subprocess PATH. A new run is required to verify the repair; [#12](https://github.com/jguida941/hypothesis/issues/12) remains open. No claim of a verified behavioral advantage is made yet. Historical upstream reproductions and previous patch-specific test results remain linked from the owning issues.

## Defect-by-defect results

Each row points to its owning fork issue and the exact executable case(s). Multiple test cases associated with a defect must be considered together; successful controls alone do not qualify a defect. Results below summarize the first recorded run across both interpreters.

| Case | Fork issue | Comparison test(s) | Upstream | Fork |
| --- | --- | --- | --- | --- |
| GW-001 | [#2 — Literal value corruption](https://github.com/jguida941/hypothesis/issues/2) | `test_GW_001_literals`, `test_GW_001_strategy_reference` (control) | NOT RUN | NOT RUN |
| GW-002 | [#3 — Local variable corruption](https://github.com/jguida941/hypothesis/issues/3) | `test_GW_002_local_binding` | NOT RUN | NOT RUN |
| GW-003 | [#4 — Captured callback binding loss](https://github.com/jguida941/hypothesis/issues/4) | `test_GW_003_distinct_captures` | NOT RUN | NOT RUN |
| GW-004 | [#5 — Module prefix corruption](https://github.com/jguida941/hypothesis/issues/5) | `test_GW_004_module_prefixes` | NOT RUN | NOT RUN |
| GW-005 | [#6 — Debug f-string semantic changes](https://github.com/jguida941/hypothesis/issues/6) | `test_GW_005_debug_label`, `test_GW_005_nested_format` | NOT RUN | NOT RUN |
| GW-006 | [#7 — Strategy cleanup corrupts literals](https://github.com/jguida941/hypothesis/issues/7) | `test_GW_006_cleanup_literals` (literal scope) | NOT RUN | NOT RUN |
| GW-007 | [#8 — Template-string expression metadata](https://github.com/jguida941/hypothesis/issues/8) | `test_GW_007_template_expression` (3.14+) | NOT RUN | NOT RUN |
| GW-008 | [#9 — Callback default becomes nothing()](https://github.com/jguida941/hypothesis/issues/9) | `test_GW_008_callback_default` | NOT RUN | NOT RUN |
| GW-009 | [#10 — User filter call removed](https://github.com/jguida941/hypothesis/issues/10) | `test_GW_009_user_filter` | NOT RUN | NOT RUN |
| OTHER-001 | [#11 — Callable prototype metadata](https://github.com/jguida941/hypothesis/issues/11) | `test_OTHER_001_callable_prototype` | NOT RUN | NOT RUN |
| SHARED-001 | [Upstream #4992](https://github.com/HypothesisWorks/hypothesis/issues/4992), [merged fix #4993](https://github.com/HypothesisWorks/hypothesis/pull/4993) | `test_SHARED_001_already_upstream` (control, not a fork advantage) | NOT RUN | NOT RUN |

## Reproduce the comparison

From a checkout of the integration branch:

```sh
python fork_checks/compare.py \
  --baseline 4667e406e2370db04d307f569294e02ed985a59b \
  --candidate 572f8323dbffc36d5ad94b084b97f78ff9eb621c \
  --output ../hypothesis-comparison-20261205
```

Use Python 3.12 and 3.14 separately, with distinct output directories. The runner requires Git, Rust, Python, and network access for dependencies. It uses detached worktrees and isolated virtual environments, a common resolved dependency set, and the same external suite for both revisions. The [fork-only workflow](.github/workflows/fork-correctness.yml) collects evidence on both interpreters.

Outputs include `comparison.md`, `comparison.json`, JUnit XML, pytest and build logs, runtime and dependency records, and a suite digest. A successful runner exit means collection completed, not that every test passed.

## Educational compatibility and maintenance cost

The [fork's purpose and semantic preservation principle](MISSION.md#our-design-philosophy) distinguish known information from information Ghostwriter cannot infer. The experiment is not qualified merely because defect cases pass. Explicit TODOs and unknown-type placeholders must remain meaningful, and ordinary generated tests and supported properties must still work.

[QUAL-001 (#13)](https://github.com/jguida941/hypothesis/issues/13) owns the additional positive controls, native regression/compatibility requirements and cost measurements. Compare production and test changes, dependencies and API behavior, generation and CI runtime, and sync/repair effort at pinned revisions. Use the same environments and workload; publish observed deltas, including regressions. No maintenance-cost claim follows from a conflict-free merge alone.

The shared comparison suite includes three educational controls. They must pass on both revisions; a fork-only failure is a regression, not a correctness improvement. They were not part of the original blocked 13-case run.

| Control | Intended behavior | Upstream | Fork |
| --- | --- | --- | --- |
| `test_EDU_001_explicit_placeholder` | Unknown input retains an explicit TODO and empty strategy; filling the gap yields a working test | NOT RUN | NOT RUN |
| `test_EDU_002_known_inference` | Known input annotation produces an executable, deterministic test with no placeholder | NOT RUN | NOT RUN |
| `test_EDU_003_property_choice` | Fuzzing passes a non-raising function; explicitly selecting idempotence detects the target's actual violation | NOT RUN | NOT RUN |

These controls and cost measurements are **not yet qualified**. The initial paired run is blocked by [#12](https://github.com/jguida941/hypothesis/issues/12). Keep this index tied to actual evidence and record new results here when available.

## Evidence interpretation

| Upstream | Fork | Meaning |
| --- | --- | --- |
| FAIL | PASS | Candidate improvement only after confirming the precise upstream semantic failure |
| FAIL | FAIL | Defect remains or failure requires investigation |
| PASS | FAIL | Possible fork regression |
| PASS | PASS | No demonstrated fork advantage |
| ERROR, SKIP or NOT RUN | Any (or vice versa) | Insufficient evidence for a paired correctness verdict |

Before closing a fork issue, link the matching run evidence, verify the intended behavior and controls, and qualify the applicable native regression and compatibility tests. A merged patch is not proof of correctness. The issue owns acceptance; the table reports observed results.

## Checkpoint history

| Date (ET) | Evidence | Result |
| --- | --- | --- |
| Before 2026-12-05 | [Upstream PR #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000) | Earlier patch validation reported 246 passed / 1 skipped (Python 3.11.18), 244 passed / 3 skipped (Python 3.12.14), format/lint/diff checks passed. Not a paired result at the current revisions. |
| 2026-12-05 | [Fork PR #1](https://github.com/jguida941/hypothesis/pull/1) | Integrated repair stack; 21 upstream commits incorporated into the fork; clean baseline preserved. Implementation delta: +337/−69 source lines; +435/−5 main test lines; four fixture lines and seven release-note lines added. |
| 2026-12-05 | [Comparison infrastructure](https://github.com/jguida941/hypothesis/commit/2f7c2ca40c7ca455078209e59538a052be4e00f4) | Added 13 executable comparison cases, runner and workflow. |
| 2026-12-05 | [First workflow run](https://github.com/jguida941/hypothesis/actions/runs/47588698220) | Both package builds failed before tests on Python 3.12 and 3.14. [#12](https://github.com/jguida941/hypothesis/issues/12) owns investigation. |
| 2026-12-05 | [Fork issues #2–#11](https://github.com/jguida941/hypothesis/issues) | Migrated all ten tracked defect records to the enabled issue tracker. |

## Maintenance

Keep fork `master` upstream-only. Pin both revisions for each comparison and preserve raw evidence (including the exact interpreter and suite digest). Update results only from the matching run; append history when revisions change. Add future defects to the fork issue tracker with stable case IDs and linked executable checks, and add rows here when they enter the comparison. Track infrastructure blockers separately from product defects. Do not silently replace older results or count an upstream-accepted fix as a fork-only advantage.
