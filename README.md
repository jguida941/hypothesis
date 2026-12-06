<div align="center">
  <img src="https://raw.githubusercontent.com/HypothesisWorks/hypothesis/master/brand/dragonfly-rainbow.svg" width="260">
</div>

# Hypothesis: correctness-focused fork

An independent fork of [Hypothesis](https://github.com/HypothesisWorks/hypothesis) that tracks upstream and investigates reproducible correctness defects in property-based testing infrastructure.

## Quality assurance

Best-effort test generation can leave explicit unknowns for developers to resolve. It should preserve known literal values, bindings and observable behavior. We test the same correctness cases against pinned upstream and fork revisions, retain the original results, and verify compatibility separately.

Ghostwriter is the initial focus after upstream [declined outstanding patches on December 5, 2026](https://github.com/HypothesisWorks/hypothesis/pull/5000#issuecomment-7447905628). The objective is to demonstrate semantic preservation and sustainable maintenance, not to claim general superiority.

## Evidence and development

| Resource | Purpose |
| --- | --- |
| [CI comparison](https://github.com/jguida941/hypothesis/actions/workflows/fork-correctness.yml) | Executed upstream-versus-fork results |
| [Evidence index](CORRECTNESS_LOG.md) | Pinned historical reports and reproduction |
| [Issues](https://github.com/jguida941/hypothesis/issues) | Defects, repair scope and acceptance |
| [Mission](MISSION.md) | Quality assurance principles |
| [Upstream record](fork_checks/UPSTREAM.md) | Original sources and historical context |
| [Development process](fork_checks/WORKFLOW.md) | Evidence and maintenance workflow |
| [Agent entry](AGENTS.md) | Resume from the actual checkout |

Branch roles: `master` is the upstream-only mirror, `development` owns active fork work, and `main` holds the reviewed public product checkpoint. Current selection and evidence are maintained on [`development`](https://github.com/jguida941/hypothesis/tree/development); the public checkpoint is not a claim of complete upstream compatibility. The PyPI command `pip install hypothesis` installs upstream, not this fork.

Original project: [documentation](https://hypothesis.readthedocs.io/en/latest/) | [website](https://hypothesis.works/) | [license](LICENSE.txt).
