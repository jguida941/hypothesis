<div align="center">
  <img src="https://raw.githubusercontent.com/HypothesisWorks/hypothesis/master/brand/dragonfly-rainbow.svg" width="300">
</div>

# Hypothesis

> An independent, correctness-focused fork of [Hypothesis](https://github.com/HypothesisWorks/hypothesis), initially focused on Ghostwriter. We preserve its educational purpose while correcting reproducible semantic defects.

## Why this fork exists

On December 5, 2026, upstream [declined further investment in the outstanding Ghostwriter issues and patches](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628). We are continuing that work here as an experiment in software correctness, not replacing Ghostwriter with another test-generation system.

### The rationale we are testing

[![Two excerpts from the December 5 upstream Ghostwriter closure comment: small mistakes were seen as beneficial for getting users to edit generated tests, and further code and CI tests were judged a poor investment.](fork_checks/assets/upstream-rationale-2026-12-05.svg)](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628)

*Source: [Zac-HD's full closure comment on PR #5000](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628), December 5, 2026. The illustration excerpts the comment; it is not a screenshot.*

The decision followed recent Ghostwriter maintenance: a [correctness fix for invalid zero-argument generated tests](https://github.com/HypothesisWorks/hypothesis/pull/4883) merged October 14, and [missing type annotations were added](https://github.com/HypothesisWorks/hypothesis/commit/b7d5433251afc9a591bd572b39485a1bff71361b) November 5. The closure establishes a change in investment priorities for the outstanding work, not a permanent ban on future contributions.

Our question is whether correcting known semantic defects requires sacrificing the original educational design or imposing disproportionate maintenance costs. We retain the same best-effort test-generation approach, explicit gaps for human authorship, supported interfaces and property-based testing goals. We do not require an LLM to replace Ghostwriter. Where the generator has enough information to preserve semantics, it should do so; where it does not, the uncertainty should remain explicit. We evaluate the distinction with executable defect cases, passing educational and compatibility controls, and measured maintenance deltas, not with assumptions about the maintainer's motives.

**Best effort should mean incomplete when necessary, not silently incorrect when the semantics are already known.** A test generator can leave users meaningful work to do without changing the meaning of their code.

[![Ghostwriter's educational purpose and semantic preservation: two compatible goals](fork_checks/educational-contract.svg)](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628)

The upstream maintainer [explained the closure](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628) by saying that having small mistakes encouraged immediate user editing and that further Ghostwriter code and CI tests were not a worthwhile investment. We distinguish an explicit gap in inferred information from a defect that silently changes information already available to the generator. We test whether the former can be preserved while the latter is corrected. The statement is historical context, not a promise that upstream will never accept another patch.

This distinction also follows the upstream [description of Ghostwriter's research and educational goals](https://github.com/HypothesisWorks/hypothesis/blob/4667e406e2370db04d307f569294e02ed985a59b/hypothesis/docs/reference/integrations.rst#L14-L49). Our focus is preserving those goals, not replacing Hypothesis or asserting a personal motive.

| Intentional educational limitations we preserve | Semantic defects we aim to correct |
| --- | --- |
| Explicit TODOs for unknown strategies | Changing known literal values |
| Placeholders for missing information | Changing local or captured name bindings |
| Assertions and properties for the user to supply | Changing callback results or format metadata |
| Limited inference of semantic properties | Removing user operations or producing misleading failures |

For example, for a parameter annotated as `Literal["text", "binary"]`, the generated strategy must draw the declared values, not `"st.text"` or `"st.binary"`. This is a preservation requirement, not a request to infer a new property. See [GW-001](https://github.com/jguida941/hypothesis/issues/2) for the reproduction and repair.

## How we demonstrate the difference

We run identical public-API checks against pinned upstream and fork revisions. A correction must reproduce the specific upstream defect, satisfy the same contract in the fork, and preserve supported behavior. Positive controls cover intentional scaffolding, ordinary inference and generated properties; native regression tests check broader compatibility. Changes should be narrow, require no unnecessary dependencies, and minimize divergence from upstream.

- [Correctness comparison and reproduction instructions](CORRECTNESS_LOG.md): observed results, revision identities and run evidence.
- [Fork issues](https://github.com/jguida941/hypothesis/issues): individual defects, reproductions, repair scope and acceptance.
- [Shared executable cases](fork_checks/test_correctness.py) and [comparison runner](fork_checks/compare.py): same checks on both implementations.
- [Educational compatibility and maintenance-cost qualification](https://github.com/jguida941/hypothesis/issues/13): verify the original purpose remains intact and measure the cost of the changes.

We do not equate a merged patch with a verified fix, claim universal correctness, or assume maintenance is free. Qualification status is recorded in the comparison, including failures and blocked runs. The goal is measurable correctness improvement with a proportionate maintenance burden.

The fork's `master` branch is reserved for the upstream-only baseline; this integration branch contains the fork changes. The original upstream project description and resources follow.

* [Website](https://hypothesis.works/)
* [Documentation](https://hypothesis.readthedocs.io/en/latest/)
* [Source code](https://github.com/hypothesisWorks/hypothesis/)
* [Contributing](https://github.com/HypothesisWorks/hypothesis/blob/master/CONTRIBUTING.rst)
* [Community](https://hypothesis.readthedocs.io/en/latest/community.html)

Hypothesis is the property-based testing library for Python. With Hypothesis, you write tests which should pass for all inputs in whatever range you describe, and let Hypothesis randomly choose which of those inputs to check - including edge cases you might not have thought about. For example:

```python
from hypothesis import given, strategies as st


@given(st.lists(st.integers()))
def test_matches_builtin(ls):
    assert sorted(ls) == my_sort(ls)
```

This randomized testing can catch bugs and edge cases that you didn't think of and wouldn't have found. In addition, when Hypothesis does find a bug, it doesn't just report any failing test case — it reports the simplest possible one. This makes property-based tests a powerful tool for debugging, as well as testing.

For instance,

```python
def my_sort(ls):
    return sorted(set(ls))
```

fails with the simplest possible failing test case:

```
Failing test case: test_matches_builtin(ls=[0, 0])
```

### Installation (upstream)

The following command installs the upstream release, not this fork. To evaluate the fork, use the revision-pinned build instructions in the [correctness comparison](CORRECTNESS_LOG.md).

To install upstream Hypothesis:

```
pip install hypothesis
```

There are also [optional extras available](https://hypothesis.readthedocs.io/en/latest/extras.html).
