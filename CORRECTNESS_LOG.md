# Fork correctness log

This fork tracks upstream Hypothesis and maintains a separate set of targeted correctness repairs. The initial focus is Ghostwriter, for which upstream [declined further patches on 2026-12-05](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628). This log records observable behavior, repair scope, and evidence, rather than treating a closed issue or merged patch as proof of correctness.

## Comparison checkpoint — 2026-12-05 (ET)

| Role | Branch / revision |
| --- | --- |
| Upstream | [HypothesisWorks/hypothesis @ 4667e406](https://github.com/HypothesisWorks/hypothesis/commit/4667e406e2370db04d307f569294e02ed985a59b) |
| Unmodified fork baseline | [master @ 4667e406](https://github.com/jguida941/hypothesis/commit/4667e406e2370db04d307f569294e02ed985a59b) |
| Integrated code candidate | [integration/ghostwriter-correctness @ 572f8323](https://github.com/jguida941/hypothesis/commit/572f8323dbffc36d5ad94b084b97f78ff9eb621c) |
| Integration | [Fork PR #1](https://github.com/jguida941/hypothesis/pull/1) — merged, no Git conflicts |
| Pinned code comparison | [4667e406...572f8323](https://github.com/jguida941/hypothesis/compare/4667e406e2370db04d307f569294e02ed985a59b...572f8323dbffc36d5ad94b084b97f78ff9eb621c) |

The candidate incorporates all 21 upstream commits that were missing from the fork's previous master, including the three upstream commits after the repair stack's common ancestor. Both master and the original five repair branches were preserved. The integration diff changes four files: 337 additions / 69 deletions in Ghostwriter implementation, 435 additions / 5 deletions in the main Ghostwriter test file, four added fixture lines, and seven release-note lines. Subsequent documentation commits do not change the pinned code candidate.

**Qualification: pending.** GitHub accepted the merge and both baseline and patch-stack ancestry were verified. No native comparative tests were run on the integrated revision for this checkpoint, and no fork CI runs or combined-status checks were returned for it. The upstream behavior below is based on the linked historical reproductions, not a fresh run at the pinned baseline. The expected corrected behavior and integrated test names are not a claim that the current candidate passes.

## Integrated repair ledger

Each row describes a distinct behavior or repair scope. Original issues and PRs are historical evidence; the integrated source and tests are in the fork. "Integrated" means code exists in the candidate, not that the latest candidate has passed qualification.

| ID | Reported upstream behavior | Expected fork behavior | Repair / evidence | Status |
| --- | --- | --- | --- | --- |
| GW-001 | Ghostwriter changes `Literal["text", "binary"]` to values `"st.text"` and `"st.binary"`; call-shaped strings can also be altered. | Preserve literal values, while qualifying actual strategy references, including strategy functions used as values. | [Issue #4994](https://github.com/HypothesisWorks/hypothesis/issues/4994), [PR #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000); `test_ghostwriter_preserves_string_literals`, `test_ghostwriter_qualifies_strategy_values`. | Integrated; qualification pending |
| GW-002 | `lambda text=1: text` can become `lambda text=1: st.text`, changing the callback result. | Preserve lexical bindings of parameters, comprehension targets and assignment expressions; qualify genuine global strategy references. | [Issue #5002](https://github.com/HypothesisWorks/hypothesis/issues/5002), [PR #5007](https://github.com/HypothesisWorks/hypothesis/pull/5007); `test_ghostwriter_preserves_lambda_parameter_reference`, `test_preserves_callback_local_names`. | Integrated; qualification pending |
| GW-003 | Distinct callbacks capturing different objects under the same name can be collapsed by textual deduplication; nested callbacks can lose free-name bindings. | Render using the original callback bindings before deduplication; retain distinct expressions and necessary imports. | [PR #5013](https://github.com/HypothesisWorks/hypothesis/pull/5013); `test_equivalent_keeps_distinct_callback_bindings`, `test_discarded_union_member_does_not_supply_an_import`. | Integrated; qualification pending |
| GW-004 | `Literal["builtins.marker"]` can become `"marker"` when module prefixes are stripped. | Preserve literal contents and avoid changing name resolution when shortening qualified references. | [Issue #5003](https://github.com/HypothesisWorks/hypothesis/issues/5003), [PR #5009](https://github.com/HypothesisWorks/hypothesis/pull/5009); `test_preserves_module_prefixes_in_literals`, `test_parameter_shadows_builtin_call`. | Integrated; qualification pending |
| GW-005 | Rewriting qualified expressions can change debug f-string labels or the format specification received by user code. | Preserve the displayed label and the original expression's formatting semantics. | [PR #5009](https://github.com/HypothesisWorks/hypothesis/pull/5009); `test_preserves_debug_labels_and_keyword_spelling`, `test_nested_debug_field_preserves_the_format_spec`. | Integrated; qualification pending |
| GW-006 | Internal strategy-representation cleanup can erase literal text such as `".filter(_can_hash)"`, alter placeholder-like strings, or remove user expressions in formatted values. | Preserve user literals and expressions in the covered contexts while still cleaning genuine internal strategy representations. | [PR #5014](https://github.com/HypothesisWorks/hypothesis/pull/5014); `test_strategy_repr_cleanup_preserves_literal_values`, `test_strategy_cleanup_preserves_user_filter_in_formatted_value`, `test_cleanup_only_changes_internal_strategy_expressions`. | Integrated; partial scope; see GW-009 |

All five original PRs were closed without merging upstream. Their heads are retained in the fork; the integrated diff is available at the pinned comparison above. The executable regression cases live in [test_ghostwriter.py](https://github.com/jguida941/hypothesis/blob/572f8323dbffc36d5ad94b084b97f78ff9eb621c/hypothesis/tests/ghostwriter/test_ghostwriter.py).

## Unresolved or unintegrated findings

| ID | Finding | Evidence | Next step |
| --- | --- | --- | --- |
| GW-007 | Python 3.14+ template-string interpolation expression metadata can change even when the evaluated value is preserved. | [Issue #5010](https://github.com/HypothesisWorks/hypothesis/issues/5010) | Reproduce at the current baseline and candidate; establish the metadata-preservation contract before repair. |
| GW-008 | A callback with a strategy function as its own default can fall back to `st.nothing()`. | [Issue #5011](https://github.com/HypothesisWorks/hypothesis/issues/5011) | Reproduce and isolate the earlier representation failure; not covered by GW-003. |
| GW-009 | A direct or list-wrapped user `.filter(_can_hash)` expression can still be removed outside lambda bodies and f-strings. | [Issue #5012](https://github.com/HypothesisWorks/hypothesis/issues/5012), explicit limitation in [PR #5014](https://github.com/HypothesisWorks/hypothesis/pull/5014) | Distinguish internal filter provenance from user expressions; retain as unresolved until the public reproduction passes. |
| OTHER-001 | `functions(like=...)` can reject callable instances that have inspectable signatures but lack function metadata. | [Issue #4950](https://github.com/HypothesisWorks/hypothesis/issues/4950), [closed PR #4951](https://github.com/HypothesisWorks/hypothesis/pull/4951) | Outside this integration; reassess scope and reproduce before adopting a repair. |

The three Ghostwriter reports above were closed upstream; closure does not establish that their reported behavior was repaired. No claim is made that all possible Ghostwriter semantic transformations are now correct.

## Prior upstream-accepted contribution (not a fork-only improvement)

| ID | Finding | Evidence | Status |
| --- | --- | --- | --- |
| SHARED-001 | `shared()` treats falsy keys (`0`, `False`, `""`, `()`) as absence, drawing independent values for equal keys. | [Issue #4992](https://github.com/HypothesisWorks/hypothesis/issues/4992), [PR #4993](https://github.com/HypothesisWorks/hypothesis/pull/4993) | Merged upstream 2026-11-30; inherited by both comparison branches. Do not count as a fork advantage. |

## Verification history

| Date | Revisions / scope | Result |
| --- | --- | --- |
| Before 2026-12-05 | [PR #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000) historical validation | PR reports CPython 3.11.18: 246 passed, 1 skipped; CPython 3.12.14: 244 passed, 3 skipped; format, lint and diff checks passed. These are author-reported results for the earlier patch, not the integrated revision. |
| 2026-12-05 (ET) | `4667e406` → `572f8323`, [fork PR #1](https://github.com/jguida941/hypothesis/pull/1) | Git merge successful, clean baseline preserved, four-file code delta verified. No runtime qualification or fork CI results obtained. |

### How to extend this log

- Keep fork master synchronized with upstream and free of fork-only edits; merge new upstream revisions into the integration branch.
- For every comparison, pin both revisions and record the Python version, dependencies, commands, and test evidence. Use the same public-API reproduction or independent oracle on both trees; confirm the baseline fails for the expected reason and the candidate passes.
- Run the existing Ghostwriter suite and broader Hypothesis regression/compatibility checks on the candidate. Record results, failures, skips, and performance or maintenance costs when measured.
- Record a new defect once, with a stable ID, reproducer, repair link, affected scope, and status. Separate discovery, reproduction, integration, qualification and upstream disposition. Do not mark a case qualified until there is evidence for the exact compared revisions. Reopen cases when new evidence invalidates the earlier result.
- Keep this file as the comparison index; link to actual issues, patches, tests and run evidence rather than duplicating their contents. Append checkpoint history and update statuses as evidence changes.
