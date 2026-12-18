# The run's review workflow

Read this when you plan an improve or new run. Write a review workflow when a review round fans
out to several agents and that shape repeats across passes. Fix mode and small runs start their
subagents directly.

Start from `review-workflow.js` in the templates folder SKILL.md names; the repo's
`.claude/workflows/design-review.js` is a worked example. Save it as
`.claude/workflows/<plugin>-review.js`. Edits under `.claude/` prompt, so batch them: write it at
touchpoint 1, and revise it only when the review's shape changes (a lens or critic added or
dropped, a phase that stopped paying off).

- **Moving parts live in the run folder.** Agents read the settled decisions, the plan and the
  owner-data line from the folder passed in `args.run`, so a changed decision edits `plan.md`.
- **Fill it from briefs.md.** Replace each `{{...}}` with that brief's text, fit the lenses and
  critics to the plugin, and give a Claude Code claims lens `agentType: 'claude-code-guide'`.
- **Keep the platform's shapes.** `export const meta = {...}` stays the first statement and a plain
  literal, and each `phase()` title matches one in `meta.phases`. Scripts have no file or shell
  access and no `import()`; agents do that work. A failed agent returns null, so filter nulls.
  At most 16 agents run at once.

Launch it by asking for `/<plugin>-review` with args, like
`{"run": ".dev-runs/2026-12-18-exam-prep", "pass": 2, "base": "<last pass commit>"}`. Add
`"full": true` on the last pass before Done, and `"critics": true` after the walking skeleton, on
a stall and before ship. The plan's critics run before it's saved, as plain subagents.
