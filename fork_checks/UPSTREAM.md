# Upstream record

Historical observations with original sources. This is not a work queue or a claim about future maintainer decisions.

## Decision on December 5, 2026

- [PR #5000, full closure rationale](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628): upstream characterized Ghostwriter as a best-effort starting point, described small mistakes as helpful for encouraging edits, and judged further code and CI tests a poor investment.
- [PR #5006, independent contributor's closure](https://github.com/HypothesisWorks/hypothesis/pull/5006#issuecomment-7447918599): patches were not being accepted at that time. [Closure event](https://github.com/HypothesisWorks/hypothesis/pull/5006#event-38352089048). This is not a permanent prohibition.

<!-- screenshots:start -->

- Original screenshot pending upload: [PR #5000: decision and rationale](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628).
- Original screenshot pending upload: [PR #5006: declined independent contribution](https://github.com/HypothesisWorks/hypothesis/pull/5006#issuecomment-7447918599).

<!-- screenshots:end -->

Original PNG identities are registered in [screenshots.json](records/upstream/screenshots.json). The projection embeds them only after verifying their exact bytes. No recreated quote card is a substitute.

## Documented behavior versus observed defects

At baseline [4667e406](https://github.com/HypothesisWorks/hypothesis/commit/4667e406e2370db04d307f569294e02ed985a59b), the [integration reference](https://github.com/HypothesisWorks/hypothesis/blob/4667e406e2370db04d307f569294e02ed985a59b/hypothesis/docs/reference/integrations.rst#L14-L49) describes a starting point for human authorship, explicit TODOs for unknown types and tests of semantic properties. The [fuzz docstring](https://github.com/HypothesisWorks/hypothesis/blob/4667e406e2370db04d307f569294e02ed985a59b/hypothesis/src/hypothesis/extra/ghostwriter.py#L1376-L1386) states:

> The resulting test checks that valid input only leads to expected exceptions.

[Upstream #4994](https://github.com/HypothesisWorks/hypothesis/issues/4994) shows `Literal["text", "binary"]` transformed into `["st.binary", "st.text"]`, neither of which is declared. [Upstream #5003](https://github.com/HypothesisWorks/hypothesis/issues/5003) reports loss of literal module prefixes. These are semantic defects, not missing assertions. The upstream [domain and distribution explanation](https://github.com/HypothesisWorks/hypothesis/blob/4667e406e2370db04d307f569294e02ed985a59b/hypothesis/docs/explanation/domain.rst) distinguishes the domain chosen for a test from the distribution selected by the library. Corrupting known values changes the domain itself. See the [CI comparison](https://github.com/jguida941/hypothesis/actions/workflows/fork-correctness.yml) and owning issues.

## Maintenance history

| Date (2026) | Original record |
| --- | --- |
| July 28 | [Additional Ghostwriter coverage](https://github.com/HypothesisWorks/hypothesis/commit/4213058e8e7839bf3fe84d615c810c4d41d7d0b6) |
| October 5 | [Updated expected-output tests](https://github.com/HypothesisWorks/hypothesis/commit/f6a8067cecc738cadb52f5d3f9e75cc93f8aff9f) |
| October 14 | [Merged zero-argument generation correction](https://github.com/HypothesisWorks/hypothesis/pull/4883) after [simplification requested in review](https://github.com/HypothesisWorks/hypothesis/pull/4883#discussion_r4114144225) |
| November 5 | [Missing type annotations](https://github.com/HypothesisWorks/hypothesis/commit/b7d5433251afc9a591bd572b39485a1bff71361b) |
| December 1 | [Simplification requested on #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000#pullrequestreview-6140784827); [revised patch and validation report](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7328517438) |
| December 5 | [Outstanding contributions declined](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628) |

Recent maintenance establishes the change in direction. It does not establish personal motives, permanent policy, or which future patches will be accepted. Record future decisions with their exact evidence.
