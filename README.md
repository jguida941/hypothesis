# Hypothesis: correctness-focused fork

An independent fork of [Hypothesis](https://github.com/HypothesisWorks/hypothesis). We track upstream and investigate whether semantic defects can be corrected while preserving supported behavior, quality, and maintainability.

Ghostwriter is our first case. Best effort should mean incomplete when necessary, not silently incorrect when the semantics are known. This matters in real quality assurance work, not just in educational examples.

## Start here

| Resource | Responsibility |
| --- | --- |
| [Mission](MISSION.md) | Purpose and design principles |
| [Upstream record](fork/UPSTREAM.md) | Original decisions, screenshots, documented behavior, and historical context |
| [Correctness comparison](CORRECTNESS_LOG.md) | Generated results from retained, revision-pinned observations |
| [Issues](https://github.com/jguida941/hypothesis/issues) | Defects, obligations, and acceptance decisions |
| [Development](fork/AUTHORITY.md) | Ownership, commands, and evidence lifecycle |
| [Agent entry](AGENTS.md) | Recover current work from the repository |

The fork's `master` tracks upstream only. The `integration/ghostwriter-correctness` branch contains fork changes. Installing `hypothesis` from PyPI installs the upstream release, not this fork. See the development guide for evaluation.

For the original project, see the [upstream README](https://github.com/HypothesisWorks/hypothesis#readme), [documentation](https://hypothesis.readthedocs.io/en/latest/), and [license](LICENSE.txt). This is an independent fork, not an official Hypothesis release.
