# The run's review workflow

Read this when you plan an improve or new run. A review workflow carries the rounds that fan out
wide: full-lens passes and critic rounds. Mid-run passes, with a diff reviewer and a cold run, and
fix mode start their subagents directly.

Start from `review-workflow.js` in the templates folder SKILL.md names; the repo's
`.claude/workflows/design-review.js` is a worked example. Save it as
`.claude/workflows/<plugin>-review.js` at touchpoint 1, and revise it only when the review's shape
changes (a lens or critic added or dropped, a phase that stopped paying off).

- **The briefs stay in briefs.md.** Agents read their brief, the shared parts and the LEAN block
  from the path passed in `args.briefs`, and the task, settled decisions and owner-data line from
  `plan.md` in `args.run`. Fill in only the `{{...}}` names, and fit the lenses to the plugin.
- **Keep the platform's shapes.** `export const meta = {...}` stays the first statement and a plain
  literal, and each `phase()` title matches one in `meta.phases`. Scripts have no file or shell
  access and no `import()`; agents do that work. A failed agent returns null; the template lists
  its lens in `missing`. At most 16 agents run at once.

Launch it by asking for `/<plugin>-review` with args, like `{"run":
".dev-runs/2026-12-18-exam-prep", "pass": 4, "mode": "improve", "briefs": "<absolute path of
briefs.md>", "work": "<checkout path, if not this one>", "eval_json": "<run folder>/eval-p4.json"}`.
Add `"critics": true` for a critic round, `"lenses": false` to run the critics alone, and in new
mode `"dryrun": true` when the design changed. Pass the cold run's `eval_json` file to
`record-pass --eval-json`.
