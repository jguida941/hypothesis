# Mission

Property-based testing is quality assurance infrastructure. Developers rely on it to evaluate software behavior in development, continuous integration, regression testing, and other real engineering settings. A test generator must not introduce misleading failures by silently changing information it already knows.

Our position is that leaving reproducible semantic defects unresolved without clearly disclosing their impact is irresponsible quality assurance practice. We disagree with treating such defects as an acceptable educational benefit. See the [upstream record](fork_checks/UPSTREAM.md) for the documented decisions and the specific mismatch with the published Ghostwriter contract.

## Design principles

| Principle | Requirement |
| --- | --- |
| Semantic preservation | Preserve known literal domains, bindings, observable callback behavior and user operations. |
| Honest incompleteness | Keep explicit unknown strategies, TODOs and user-supplied properties. Do not invent information. |
| Supported behavior | Preserve existing interfaces and intended test generation, not defective incidental behavior. |
| Evidence before acceptance | Reproduce the same failure on upstream and show the intended behavior on the fork; retain valid controls and test broader compatibility. |
| Maintainability | Prefer small cohesive repairs, existing dependencies and supported APIs. Measure source divergence, CI cost, and integration effort. |
| Transparency | Disclose unresolved defects, regressions, limits and evidence gaps. Apply the same standards to our own work. |

## Research question

Can we correct demonstrated semantic defects while retaining the intended functionality, quality, and maintainability of Hypothesis?

This is a falsifiable objective, not a blanket claim of superiority or zero maintenance. The [CI comparison](https://github.com/jguida941/hypothesis/actions/workflows/fork-correctness.yml) reports observed results; the [evidence index](CORRECTNESS_LOG.md) links selected historical records. [Qualification issue #13](https://github.com/jguida941/hypothesis/issues/13) owns the compatibility and cost acceptance criteria. We maintain an independent version of Hypothesis. Our work is for this fork and its users, not for upstream contribution or approval. We track upstream changes, credit fixes made upstream, retire superseded fork patches, and requalify our corrections after synchronization. Ghostwriter is the first case, not the limit of this mission.
