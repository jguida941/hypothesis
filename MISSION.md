# Mission

Property-based testing is quality assurance infrastructure. Known input domains, bindings and executable expressions should retain their meaning when a test is generated. Best-effort generation may leave explicit unknowns or ask a developer to supply a property; it should not silently change information it already knows.

This independent fork investigates whether demonstrated semantic defects can be corrected while preserving the intended functionality, compatibility and maintainability of Hypothesis.

## Design principles

| Principle | Requirement |
| --- | --- |
| Semantic preservation | Preserve literal values, name resolution, observable callable behavior, user operations and expression metadata. |
| Honest incompleteness | Keep explicit unknown strategies, TODOs and user-supplied properties. Do not invent information. |
| Compatibility | Preserve supported public interfaces and intended test generation. |
| Evidence before acceptance | Demonstrate the original failure, the corrected behavior, applicable controls and native regression coverage at identified revisions. |
| Maintainability | Prefer focused repairs and existing dependencies. Measure source divergence, runtime cost and upstream integration effort. |
| Transparency | Report unresolved defects, regressions, limits and evidence gaps in this fork as well as upstream. |

See [comparative evidence](CORRECTNESS_LOG.md), [owning issues](https://github.com/jguida941/hypothesis/issues), and [compatibility qualification #13](https://github.com/jguida941/hypothesis/issues/13). The [upstream record](fork_checks/UPSTREAM.md) provides historical context, not a correctness oracle. Credit upstream corrections and retire superseded fork patches after verification.
