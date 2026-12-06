# Fork development process

One owner per question. This fork owns its public documentation, work selection and evidence. External development methods and records remain outside this repository.

| Question | Owner |
| --- | --- |
| What is the fork for? | [README](../README.md) and [mission](../MISSION.md) (principles) |
| Why was it created? | [Upstream record](UPSTREAM.md) and original sources |
| What is selected and next? | [state.json](state.json), not chat or handoff Markdown |
| What must each defect establish? | [Owning GitHub issue](https://github.com/jguida941/hypothesis/issues) |
| Which executable check belongs to which issue? | [cases.json](cases.json) |
| What happened at a particular revision? | Original [comparison reports](records/comparisons/) and linked run artifacts |
| How are results displayed? | [CI comparison summary](https://github.com/jguida941/hypothesis/actions/workflows/fork-correctness.yml) and local `project.py table`; the [evidence index](../CORRECTNESS_LOG.md) links original records |
| What does the product actually do? | Product source and native tests at the inspected revision |

## Work sequence

1. Run `python3 -B fork_checks/project.py orient`. Inspect branch, HEAD, dirty changes, selected issue, evidence identities, and pending attachments. Read the actual issue and relevant source. The view does not authorize work. Inspect the actual working suite and tracked product changes; a prior comparison does not cover them automatically.
2. Use the [defect](templates/defect.md) or [documentation](templates/documentation.md) issue template. Register reproduction, affected contract, scope, positive control and acceptance criteria before repair work. Label product defects `bug` and documentation work `documentation`. Add the stable case name and issue link to `cases.json` in the same change as its executable test. Retain case identities and owners for historical comparisons. New registered cases outside the selected evidence display NOT OBSERVED. Keep one selected issue in `state.json`; change its revision when selection or next action changes.
3. Reproduce upstream, repair only the responsible boundary, and run the same external checks and applicable native suite against pinned revisions. Keep the raw outputs and inspect exact failure causes. No product fix is accepted merely because integration or a workflow succeeded.
4. Record a completed comparison using the original JSON outputs (not retyped summaries), exact baseline and candidate, and run/job/artifact IDs:

   ```sh
   python3 -B fork_checks/project.py record --run RUN_ID \
     --baseline BASE_SHA --candidate CANDIDATE_SHA \
     --report 3.12 JOB_ID ARTIFACT_ID /path/to/3.12/comparison.json \
     --report 3.14 JOB_ID ARTIFACT_ID /path/to/3.14/comparison.json
   ```

   The command validates case coverage, hashes, identities, completion and suite bytes; it refuses overwriting a run. It cannot authenticate a manually supplied GitHub locator. Review it against the actual producer. Retain incomplete builds separately in the owning issue and original run; do not turn them into semantic outcomes. For an existing run, retain the exact report, not a recreated one.
5. After review, update `comparison_run` and increment the state revision. Run `python3 -B fork_checks/project.py render`, then `python3 -B fork_checks/project.py check`. A stale projection (including changed bytes), malformed report, unregistered current test, missing link, or incorrect screenshot is a refusal. Do not manually edit the generated evidence index. Use `python3 -B fork_checks/project.py table` for the selected historical report.
6. Link the evidence in the owning issues. Review native regression coverage, affected controls, and actual source changes. Record acceptance or unresolved work in the issue; then select the next issue in state. Commit only the owned slice. Preserve prior evidence unchanged.

## CI results

The comparison workflow pins one upstream and one fork revision before the matrix. Each interpreter produces its original comparison JSON and logs. The final job downloads reports from the same run attempt, validates their revision, suite digest, interpreter and complete case inventory, and renders a normal GitHub Markdown table. It rejects missing evidence, unexpected skips, errors, failed controls and upstream-pass/fork-fail regressions. Unresolved defects remain visible; a successful summary does not accept repairs.

The checked-in comparison page links to CI rather than storing PASS/FAIL rows. The original retained reports preserve historical observations. Do not combine attempts or relabel a historical run as current. Retain needed artifacts before expiry.

## Screenshot custody

Retain the original user-provided PNGs unchanged. For presentation, use a rectangular, lossless crop containing the complete comment. Register the original and derived file digests, original dimensions, crop coordinates (left, top, right, bottom; right/bottom exclusive), and decoded RGBA pixel digest in [screenshots.json](records/upstream/screenshots.json). Verify the crop pixels against the original rectangle before registering it. The projection checks file identities, bounds and dimensions and links each crop to the original comment; it does not independently decode and compare pixels. Missing originals or crops block the strict check. Never replace evidence with a recreated quote.

## Check boundaries

Run the cheap projection controls with `python3 -B -m unittest discover -s fork_checks -p test_project.py -v`. They challenge stale Markdown, changed report bytes, wrong revisions, incomplete runs, missing cases, invalid outcomes, wrong suite bytes, duplicate jobs, and screenshot custody. The projection validates relationships and byte identity; it is not semantic or native assurance. A completed comparison remains historical when product code or suite changes. Run the mechanical check independently of expensive native execution. Preserve `master` as the clean upstream baseline and use a scoped fork branch or the designated integration branch. No automatically scheduled repair, upstream write or acceptance.
