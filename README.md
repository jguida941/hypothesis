<div align="center">
  <img src="https://raw.githubusercontent.com/HypothesisWorks/hypothesis/master/brand/dragonfly-rainbow.svg" width="300">
</div>

# Hypothesis — correctness-focused fork

An independent fork of [Hypothesis](https://github.com/HypothesisWorks/hypothesis) that tracks upstream and investigates whether known semantic defects can be corrected without sacrificing the original functionality, quality, or maintainability of the library. Our initial focus is Ghostwriter.

## Why this fork exists

On December 5, 2026, upstream [closed outstanding Ghostwriter work](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628) and [declined another contributor's patch](https://github.com/HypothesisWorks/hypothesis/pull/5006#issuecomment-7447918599). We disagree with treating silent semantic errors as an acceptable consequence of a best-effort educational tool. We believe the same educational goals can be met with more reliable generated tests and proportionate maintenance costs, and intend to demonstrate that with reproducible evidence.

**Best effort should mean incomplete when necessary, not silently incorrect when the semantics are already known.**

[![Two compatible goals: retain educational scaffolding and correct semantic corruption.](fork_checks/educational-contract.svg)](MISSION.md#our-design-philosophy)

## The rationale we are testing

See [our mission and design philosophy](MISSION.md) for the original comments, the tension with upstream's documented behavior, and the standards we hold ourselves to. We preserve TODOs, user-supplied properties, and explicit unknowns; we aim to correct transformations that change known values or executable behavior.

## Evidence and development

| Resource | Purpose |
| --- | --- |
| [Mission](MISSION.md) | Principles, upstream context, and our falsifiable research question |
| [Correctness comparison](CORRECTNESS_LOG.md) | Revision-pinned outcomes and reproduction instructions |
| [Issue tracker](https://github.com/jguida941/hypothesis/issues) | Defects, scope, and acceptance decisions |
| [Comparison cases](fork_checks/test_correctness.py) · [runner](fork_checks/compare.py) | Identical tests against both revisions |
| [Qualification #13](https://github.com/jguida941/hypothesis/issues/13) | Educational compatibility, native regression checks, and maintenance costs |

A merged patch is not a verified correction. See the comparison log for measured results and unresolved cases; compatibility and cost parity are objectives, not established guarantees.

The `master` branch remains the upstream-only comparison baseline. The `integration/ghostwriter-correctness` branch contains the fork changes. `pip install hypothesis` installs the upstream release; evaluate this fork using the [pinned comparison instructions](CORRECTNESS_LOG.md#reproduce-the-comparison).

## Original project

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

For upstream installation and optional extras, see the [official documentation](https://hypothesis.readthedocs.io/en/latest/extras.html).
