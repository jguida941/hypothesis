# Working in the fork

Use `development` for active work. The state on `main` or another historical revision is a snapshot, not the current selector. From the actual checkout run:

```sh
python3 -B fork_checks/project.py orient
```

Read the selected issue, [mission](MISSION.md), [development process](fork_checks/WORKFLOW.md), and the original evidence identified by state. Compare intended behavior, actual source and observed results before changing code. Do not infer authorization, acceptance, or current work from chat history or generated Markdown. Keep the upstream-only baseline unchanged.
