# Upstream versus fork: correctness comparison

The independent fork tracks upstream Hypothesis and addresses reproducible correctness defects. Upstream [declined further Ghostwriter patches on December 5, 2026](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628). The comparison concerns observable software behavior, not maintainer intent.

## Pinned initial comparison

- Upstream baseline: [4667e406](https://github.com/HypothesisWorks/hypothesis/commit/4667e406e2370db04d307f569294e02ed985a59b) (fork `master`).
- Integrated code candidate: [572f8323](https://github.com/jguida941/hypothesis/commit/572f8323dbffc36d5ad94b084b97f78ff9eb621c) (five repair PRs, [fork PR #1](https://github.com/jguida941/hypothesis/pull/1)).
- [Pinned implementation diff](https://github.com/jguida941/hypothesis/compare/4667e406e2370db04d307f569294e02ed985a59b...572f8323dbffc36d5ad94b084b97f78ff9eb621c). No Git merge conflicts. Runtime qualification is separate.

**Comparison status: NOT RUN at these pins.** Historical reports and merged code are not a substitute for freshly executed cases. The new suite is in [fork_checks/test_correctness.py](fork_checks/test_correctness.py). The runner produces the actual per-test outcomes, not inferred PASS/FAIL labels.

## Defect-by-defect comparison and issue backlog

Each row is an issue-ready record: a stable ID, observed upstream behavior, expected behavior, original report/repair, executable oracle, and current disposition. The exact historical reproductions are linked. All rows stay unqualified until the same test is executed on both revisions and the recorded failure is reviewed.

**Issue-tracker blocker:** GitHub returned HTTP 410 ("Issues has been disabled in this repository") when attempting to create GW-001. Enable Issues in the fork's Settings → General → Features, then create one fork issue per GW/OTHER row, retaining these IDs and the linked test and historical evidence. Do not close the issues merely because a patch was integrated. This table serves as the single backlog until migration; replace its issue-title links with actual fork issue links after creation.

| ID / issue title | Historically reported upstream behavior | Required behavior | Origin / repair | Executable comparison case(s) | Upstream at pin | Fork at pin | Repair state |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GW-001: Literal value corruption | `Literal["text","binary"]` produces values prefixed with `st.`; call-shaped strings can also be changed. | Preserve literal data; retain genuine strategy references. | [#4994](https://github.com/HypothesisWorks/hypothesis/issues/4994) / [#5000](https://github.com/HypothesisWorks/hypothesis/pull/5000) | `test_GW_001_literals`, `test_GW_001_strategy_reference` (control) | Not run | Not run | Integrated |
| GW-002: Local variable corruption | `lambda text=1: text` can return `st.text` rather than 1. | Preserve lexical bindings and callback results. | [#5002](https://github.com/HypothesisWorks/hypothesis/issues/5002) / [#5007](https://github.com/HypothesisWorks/hypothesis/pull/5007) | `test_GW_002_local_binding` | Not run | Not run | Integrated |
| GW-003: Captured callback binding loss | Distinct defaults capturing the module `fractions` and strategy `st.fractions` can collapse to one generated branch. | Execute both distinct callback bindings in equivalence tests. | [#5013](https://github.com/HypothesisWorks/hypothesis/pull/5013), related to #5002 | `test_GW_003_distinct_captures` | Not run | Not run | Integrated |
| GW-004: Module prefix corruption | `"builtins.marker"`, `"__main__.marker"` and `"hypothesis.strategies.marker"` can become `"marker"`. | Preserve literal values and avoid changing binding semantics. | [#5003](https://github.com/HypothesisWorks/hypothesis/issues/5003) / [#5009](https://github.com/HypothesisWorks/hypothesis/pull/5009) | `test_GW_004_module_prefixes` | Not run | Not run | Integrated |
| GW-005: Debug f-string semantic changes | Module rewriting can change debug labels and the format specification passed to user code. | Preserve displayed text and nested formatting semantics. | [#5009](https://github.com/HypothesisWorks/hypothesis/pull/5009) | `test_GW_005_debug_label`, `test_GW_005_nested_format` | Not run | Not run | Integrated |
| GW-006: Strategy cleanup corrupts literal/user expressions | Internal cleanup can erase `".filter(_can_hash)"` and placeholder-like strings; some user expressions can also be altered. | Preserve user literal text and expressions; maintain intentional cleanup of genuine internal filters. | [#5014](https://github.com/HypothesisWorks/hypothesis/pull/5014) | `test_GW_006_cleanup_literals` (literal scope); additional existing regression tests linked in PR | Not run | Not run | Partially addressed; GW-009 remains |
| GW-007: Template-string expression metadata changes | Python 3.14+ interpolation expression changes from `builtins.len(xs)` to `len(xs)`. | Preserve observable expression metadata and value. | [#5010](https://github.com/HypothesisWorks/hypothesis/issues/5010) | `test_GW_007_template_expression` (3.14+) | Not run | Not run | Unresolved |
| GW-008: Callback default becomes nothing() | A callback with a strategy function as its own default can produce `st.nothing()`. | Generate an executable callback with the correct original default. | [#5011](https://github.com/HypothesisWorks/hypothesis/issues/5011) | `test_GW_008_callback_default` | Not run | Not run | Unresolved |
| GW-009: User filter call removed | A direct or list-wrapped user `.filter(_can_hash)` call can be erased, passing the receiver instead. | Preserve user calls; distinguish internal filter provenance. | [#5012](https://github.com/HypothesisWorks/hypothesis/issues/5012), explicit limitation of [#5014](https://github.com/HypothesisWorks/hypothesis/pull/5014) | `test_GW_009_user_filter` | Not run | Not run | Unresolved |
| OTHER-001: Callable prototype metadata | A callable instance with an inspectable signature can fail with missing function metadata. | Generate a callback with the expected interface and return value. | [#4950](https://github.com/HypothesisWorks/hypothesis/issues/4950) (open upstream) / [#4951](https://github.com/HypothesisWorks/hypothesis/pull/4951) (closed) | `test_OTHER_001_callable_prototype` | Not run | Not run | Unintegrated, outside Ghostwriter |

**Control — not a fork advantage:** [#4992](https://github.com/HypothesisWorks/hypothesis/issues/4992), fixed by [#4993](https://github.com/HypothesisWorks/hypothesis/pull/4993) upstream on November 30. `test_SHARED_001_already_upstream` checks equal falsy keys share a value in both versions.

## Produce real comparison evidence

From a checkout of this integration branch, run:

```sh
python fork_checks/compare.py \
  --baseline 4667e406e2370db04d307f569294e02ed985a59b \
  --candidate 572f8323dbffc36d5ad94b084b97f78ff9eb621c \
  --output ../hypothesis-comparison-20261205
```

Use Python 3.12 and 3.14 in separate runs with distinct output directories (3.14 is necessary for GW-007). The runner builds two detached worktrees in isolated virtual environments, resolves a common dependency set once, installs each revision without changing that set, runs an identical external suite, and captures JUnit XML, test output, package versions, dependency lock, suite digest, and actual commit SHAs. It requires Git, Rust, Python, and network access for build dependencies. The [fork-only workflow](.github/workflows/fork-correctness.yml) collects both interpreter reports when fork Actions are enabled; the workflow's success means collection completed, not that all tests passed.

Report artifacts:

- `comparison.md`: actual side-by-side outcomes for every case.
- `comparison.json`: machine-readable results with pinned revisions, interpreter and suite digest.
- `baseline.xml`, `candidate.xml`, and corresponding pytest/build logs: failure evidence and blockers.
- `common-dependencies.txt`, runtime and freeze logs: environment evidence.

A FAIL/PASS pair counts as an improvement only after checking that the baseline failed for the intended semantic defect rather than an unrelated error. PASS/FAIL is a possible regression. FAIL/FAIL remains unresolved, PASS/PASS is not a fork advantage, SKIP/ERROR/NOT RUN are not correctness evidence. Do not cherry-pick only passing cases. Run the full existing Ghostwriter suite and broader compatibility/regression tests independently before declaring a code candidate qualified.

## Checkpoint history

| Date | Evidence | Result |
| --- | --- | --- |
| Before 2026-12-05 | [PR #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000) reports earlier patch validation | CPython 3.11.18: 246 passed, 1 skipped; CPython 3.12.14: 244 passed, 3 skipped; format/lint/diff checks passed. Not a fresh comparison at these pins. |
| 2026-12-05 ET | [Integration PR #1](https://github.com/jguida941/hypothesis/pull/1) | Git merge successful; 21 upstream commits incorporated; baseline preserved; four-file code diff (337 source additions/69 deletions, 435 test additions/5 deletions, four fixture lines, seven release-note lines). No runtime results obtained. |
| 2026-12-05 ET | Identical public API comparison suite and runner added | Issue tracker disabled; local environment cannot clone GitHub or install required dependencies. Comparison and native qualification pending. |

## Ongoing maintenance

Keep master upstream-only. For every upstream sync pin the actual baseline and candidate, run identical cases, review exact failure evidence, append the checkpoint and link the retained raw evidence. Update table cells only from the corresponding pinned results, never from issue closure or patch presence. Add newly found cases with stable IDs and migrate them to the fork issue tracker once enabled. Keep the issue tracker responsible for unresolved work and this document responsible for the cross-version comparison; do not maintain two independent sources of defect status.
