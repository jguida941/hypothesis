# Mission

A property-based testing library should meet the correctness standards it asks users to apply to their software. Our objective is to correct reproducible semantic defects while preserving Hypothesis's supported behavior, quality, and maintainability. Ghostwriter is the first experiment, not the limit of the mission.

## Design philosophy

**Best effort permits explicit incompleteness, not silent corruption of known semantics.**

Ghostwriter helps people write tests. Its educational purpose is useful, but it is also a public interface in a testing library used in software development. A generated test can influence real QA decisions. An incorrect generated test may lead someone to modify correct application code or overlook a defect. Users remain responsible for reviewing generated tests; that does not remove the generator's responsibility to preserve information it already knows.

| Preserve | Correct |
| --- | --- |
| Explicit TODOs and unknown strategies | Changes to declared literal domains |
| User-supplied properties and assertions | Changes to lexical and captured bindings |
| Limited inference and editable scaffolding | Changes to callback behavior and observable metadata |
| Existing supported interfaces and properties | Removed user operations and misleading test failures |

We consider knowingly retaining reproducible semantic defects without specific disclosure inconsistent with responsible QA maintenance. A project may decline an implementation or limit investment, but that does not invalidate a defect. The [historical upstream record](fork/UPSTREAM.md) documents the decision and the gap between documented and observed behavior.

## Standards

- Repair the responsible semantic boundary, rather than accumulating unrelated special cases.
- Preserve supported functionality; make unknown information explicit. Do not replace Ghostwriter with an LLM.
- Demonstrate defects through identical public-API counterexamples and nearby valid controls on pinned revisions.
- Measure implementation size, dependency changes, runtime, regression coverage, and sync effort. Maintainability parity is a goal to test, not a promise of zero cost.
- Publish failures, unresolved cases, and limitations alongside improvements. Credit upstream corrections and remove redundant fork changes.

The [qualification issue](https://github.com/jguida941/hypothesis/issues/13) owns the experimental acceptance criteria. The [comparison](CORRECTNESS_LOG.md) reports observed outcomes, not universal correctness. We apply the same standards to this fork and welcome reproducible counterexamples to our claims.
