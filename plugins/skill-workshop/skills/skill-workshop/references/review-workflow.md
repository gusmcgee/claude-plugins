# The run's review workflow

Read this when review rounds will fan out to many agents pass after pass. Mid-run passes and fix
mode start their subagents directly. The repo's `.claude/workflows/design-review.js` is a worked
example; write the run's own as `.claude/workflows/<plugin>-review.js` at touchpoint 1, and
revise it when the review's shape changes.

- Agents get their brief with `run.py ref briefs.md#<role>` and the task, settled decisions and
  owner-data line from the run's `plan.md`. Keep briefs in briefs.md, not in the script.
- `export const meta = {...}` stays the first statement and a plain literal, and each `phase()`
  title matches one in `meta.phases`. Scripts have no file or shell access; agents do that work.
- A failed agent returns null: list its lens as missing and run it again. At most 16 agents run
  at once. Verifiers run on Sonnet.
