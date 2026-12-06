# Upstream record

Historical evidence, not current work selection or proof of the fork's correctness.

## December 5, 2026

[PR #5000 closure comment](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628): the maintainer characterized Ghostwriter as a best-effort educational starting point, considered small mistakes helpful in motivating user edits, pointed to LLM-assisted generation, and judged additional code and CI tests a poor investment.

[PR #5006 closure comment](https://github.com/HypothesisWorks/hypothesis/pull/5006#issuecomment-7447918599) and [closure event](https://github.com/HypothesisWorks/hypothesis/pull/5006#event-38352089048): another contributor's proposed repair for [literal-prefix corruption](https://github.com/HypothesisWorks/hypothesis/issues/5003) was declined because patches were not being accepted at that time.

[Original screenshots](records/upstream/SCREENSHOTS.md) link to their original comments. The source comments are canonical. No recreated quotation graphic substitutes for a missing screenshot.

## Maintenance before the decision

| Date (2026) | Source |
| --- | --- |
| July 28 | [Additional Ghostwriter and CLI coverage](https://github.com/HypothesisWorks/hypothesis/commit/4213058e8e7839bf3fe84d615c810c4d41d7d0b6) |
| October 5 | [Expected-output tests updated](https://github.com/HypothesisWorks/hypothesis/commit/f6a8067cecc738cadb52f5d3f9e75cc93f8aff9f) |
| October 14 | [Zero-argument generated-test correction merged](https://github.com/HypothesisWorks/hypothesis/pull/4883) after [review](https://github.com/HypothesisWorks/hypothesis/pull/4883#discussion_r4114144225) |
| November 5 | [Missing type annotations added](https://github.com/HypothesisWorks/hypothesis/commit/b7d5433251afc9a591bd572b39485a1bff71361b) |
| December 1 | [Simplification requested on #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000#pullrequestreview-6140784827) |
| December 1-2 | [Revised implementation and reported validation](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7328517438) |
| December 5 | [Outstanding work closed](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628) |

This establishes recent maintenance and a changed investment decision, not a permanent ban on future patches. Record future decisions against their actual revisions. Do not infer motives.

## Documented behavior versus the defect

The [upstream educational documentation](https://github.com/HypothesisWorks/hypothesis/blob/4667e406e2370db04d307f569294e02ed985a59b/hypothesis/docs/reference/integrations.rst#L14-L49) describes human-authored completions, explicit placeholders, and testing semantic properties. The [`fuzz()` docstring](https://github.com/HypothesisWorks/hypothesis/blob/4667e406e2370db04d307f569294e02ed985a59b/hypothesis/src/hypothesis/extra/ghostwriter.py#L1376-L1386) describes checking valid input for expected exceptions.

[Report #4994](https://github.com/HypothesisWorks/hypothesis/issues/4994) demonstrates that `Literal["text", "binary"]` can become `st.sampled_from(["st.binary", "st.text"])`. Neither generated value satisfies the declared input domain. The [fork case](https://github.com/jguida941/hypothesis/issues/2) owns the correctness contract. See the [generated comparison](../CORRECTNESS_LOG.md) for the recorded test outcomes and the [mission](../MISSION.md) for our position.
