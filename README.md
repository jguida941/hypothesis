<div align="center">
  <img src="https://raw.githubusercontent.com/HypothesisWorks/hypothesis/master/brand/dragonfly-rainbow.svg" width="260">
</div>

# Hypothesis: correctness-focused fork

An independent fork of [Hypothesis](https://github.com/HypothesisWorks/hypothesis) focused on reproducible semantic defects in property-based testing infrastructure. We track upstream and aim to preserve its functionality, quality, and maintainability.

## Why this fork exists

Testing infrastructure is used to make software quality decisions, not just to teach testing. A known input domain or executable expression should not silently change during test generation. We are continuing Ghostwriter correctness work after upstream [declined the outstanding patches](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628).

**Best effort means explicit uncertainty when necessary, not silent corruption of known semantics.**

[![Preserve supported behavior and correct semantic defects.](fork_checks/educational-contract.svg)](MISSION.md)

## Start here

| Resource | Purpose |
| --- | --- |
| [Mission](MISSION.md) | Quality assurance standards and design principles |
| [Upstream record](fork_checks/UPSTREAM.md) | Source comments, documentation, and historical evidence |
| [Comparison](CORRECTNESS_LOG.md) | Generated, revision-pinned test results |
| [Issues](https://github.com/jguida941/hypothesis/issues) | Defects and acceptance decisions |
| [Development process](fork_checks/WORKFLOW.md) | Repeatable work and evidence procedure |
| [Agent entry](AGENTS.md) | Resume from the actual checkout |

The fork's `master` remains the upstream-only baseline. Fork work lives on `integration/ghostwriter-correctness`. The PyPI command `pip install hypothesis` installs the upstream package, not this fork. See the comparison for reproduction instructions.

Original project: [documentation](https://hypothesis.readthedocs.io/en/latest/) | [website](https://hypothesis.works/) | [license](LICENSE.txt).
