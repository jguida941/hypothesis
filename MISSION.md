# Mission: correctness without sacrificing maintainability

We believe a property-based testing library should be held to the same correctness standards it encourages its users to apply to their own software. This independent fork investigates whether known semantic defects can be corrected while retaining Hypothesis's quality, supported behavior, and maintainability. Ghostwriter is the first concrete case, not the limit of the mission.

## Why we are continuing this work

On December 5, 2026, Zac-HD closed outstanding Ghostwriter issues and pull requests in [the explanation on PR #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628). The explanation characterized Ghostwriter as a best-effort educational tool, regarded some small mistakes as helpful in encouraging users to edit the output, pointed to LLM-assisted test generation, and judged additional Ghostwriter code and CI tests a poor investment.

[![Visual excerpt of the December 5 closure rationale.](fork_checks/assets/upstream-rationale-2026-12-05.svg)](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628)

*Source: [full original comment](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628). This illustration contains excerpted text, not a screenshot.*

In [the closure comment on PR #5006](https://github.com/HypothesisWorks/hypothesis/pull/5006#issuecomment-7447918599), a separate contributor's correction for literal-prefix corruption was declined because Ghostwriter patches were not being accepted at that time. [Closure event](https://github.com/HypothesisWorks/hypothesis/pull/5006#event-38352089048) · [Original defect report](https://github.com/HypothesisWorks/hypothesis/issues/5003). This was a separate implementation and contributor, not merely a rejection of our patch stack.

The stated rationale is a decision about investment priorities. It does not disprove the reported counterexamples or establish that the defects must remain for Ghostwriter to fulfill its purpose. The wording also does not establish a permanent ban on contributions.

### The change in maintenance direction

| Date (2026) | Public upstream record |
| --- | --- |
| July 28 | [Additional Ghostwriter and CLI coverage](https://github.com/HypothesisWorks/hypothesis/commit/4213058e8e7839bf3fe84d615c810c4d41d7d0b6) |
| October 5 | [Updated expected-output tests](https://github.com/HypothesisWorks/hypothesis/commit/f6a8067cecc738cadb52f5d3f9e75cc93f8aff9f) |
| October 14 | [Merged correction for invalid zero-argument generated tests](https://github.com/HypothesisWorks/hypothesis/pull/4883) following [a maintainer-requested simplification](https://github.com/HypothesisWorks/hypothesis/pull/4883#discussion_r4114144225) |
| November 5 | [Added missing Ghostwriter type annotations](https://github.com/HypothesisWorks/hypothesis/commit/b7d5433251afc9a591bd572b39485a1bff71361b) |
| December 1–2 | [Requested a simpler implementation on #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000#pullrequestreview-6140784827); [received a revised implementation and reported validation](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7328517438) |
| December 5 | [Closed #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628) and [declined #5006](https://github.com/HypothesisWorks/hypothesis/pull/5006#issuecomment-7447918599) under the new stated investment decision |

This history is evidence that Ghostwriter was recently maintained, including correctness work. It is not proof that upstream cannot change priorities. We will evaluate future upstream corrections at their actual revisions, credit them, and remove redundant fork differences. We will not infer motives or treat future contributions as foregone conclusions.

## Where we disagree with the documented behavior

The [upstream research and educational documentation](https://github.com/HypothesisWorks/hypothesis/blob/4667e406e2370db04d307f569294e02ed985a59b/hypothesis/docs/reference/integrations.rst#L14-L49) describes tests as editable starting points for human authorship, including explicit TODOs for unknown strategies. It also describes fallback tests in terms of valid input and discusses checking semantic properties. We agree with those goals.

The [public `ghostwriter.fuzz()` docstring](https://github.com/HypothesisWorks/hypothesis/blob/4667e406e2370db04d307f569294e02ed985a59b/hypothesis/src/hypothesis/extra/ghostwriter.py#L1376-L1386) states:

> The resulting test checks that valid input only leads to expected exceptions.

However, the [original report #4994](https://github.com/HypothesisWorks/hypothesis/issues/4994) shows a declared input domain of `Literal["text", "binary"]` becoming `["st.binary", "st.text"]`. Both generated values are outside the declared domain. This is a specific contradiction between the documented purpose and observed behavior, not evidence that every generated test is incorrect. The [literal-prefix report #5003](https://github.com/HypothesisWorks/hypothesis/issues/5003) identifies the reverse problem: removing a prefix from data as if it were executable code.

In our view, knowingly leaving reproducible semantic defects unresolved while continuing to present a testing feature without a specific warning about those defects falls short of responsible maintenance practice. A project can reasonably decline a proposed implementation, limit scope, or retire a feature. It should distinguish a confirmed unresolved defect from an invalid report and disclose known limitations that undermine documented behavior. A contributor should not have to discover those limitations by debugging a generated test against correct application code.

This is criticism of a documented maintenance decision, not a judgment about the individuals who built Hypothesis.

## Our design philosophy

**A generated test may be incomplete; it should not silently change semantics that are already known.**

| Preserve intentional educational limits | Correct silent semantic defects |
| --- | --- |
| Explicit TODOs and unknown-type placeholders | Changed literal values and input domains |
| Properties and assertions for humans to supply | Altered local or captured bindings |
| Limited inference where evidence is insufficient | Changed callback behavior and observable metadata |
| A useful, editable starting point | Removed user operations and misleading test failures |

Preserving a declared value requires no new property inference. If information is unknown, expose the gap rather than inventing a strategy. When a transformation is possible, preserve its known meaning; when preservation cannot be established, retain a safe representation or make the limitation explicit. We do not aim to generate perfect test suites or replace Ghostwriter with an LLM.

Our maintenance standards are narrow changes at the responsible semantic boundary, executable counterexamples, preservation of supported APIs and educational scaffolding, reviewable diffs, and no unnecessary dependencies. We welcome corrections to our own claims, tests, and implementations and apply the same standard to fork code as to upstream code.

## What would prove the mission

The hypothesis is testable: **semantic correctness can improve without degrading the original educational experience, existing supported behavior, or maintainability beyond a proportionate cost.** The following requirements are owned by [QUAL-001 (#13)](https://github.com/jguida941/hypothesis/issues/13); individual defect acceptance remains in the owning issues.

| Evidence | Acceptance criterion |
| --- | --- |
| Reproducible defects | Identical public-API cases fail for the specified reason on a pinned upstream revision and pass on the fork. |
| Educational controls | Both revisions preserve explicit unknowns, ordinary inference, and user-selected properties. |
| Compatibility | Native Ghostwriter tests and broader applicable regression checks pass; justified output differences are reviewed individually. |
| Maintainability | Record production and test diff, API/dependency changes, comparable runtime and CI cost, upstream-sync conflicts and repair effort. |
| Honesty | Publish unresolved defects, regressions, skips, and build failures alongside successes; credit upstream fixes and retire redundant patches. |

The [correctness comparison](CORRECTNESS_LOG.md) contains actual outcomes and reproduction instructions. It is the evidence index, not a second issue tracker. The [issue tracker](https://github.com/jguida941/hypothesis/issues) owns work and acceptance. We will not claim universal correctness or zero maintenance burden: those do not follow from passing individual tests or a clean merge. We will also not claim equivalent quality or maintenance cost until we have measured the relevant outcomes.

Our mission is to make a constructive, reproducible case for correctness, not to win a personal dispute.
