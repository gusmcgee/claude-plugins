# skill-workshop

A Claude Code plugin that runs the development loop for the skill plugins in this repo. It plans
the work with exit gates that run as commands, gets a walking skeleton running early, builds tests
first, sends blind reviewers and critics over the result, tests it with cold runs, and stops when
the gates pass and a review finds only wording. You see it twice: once to approve the plan, and
once for the final report.

It's built for working on this monorepo, not as a general plugin. It depends on Anthropic's
skill-creator plugin, which gets installed with it.

## Install

From the repo root, once per clone:

```text
claude plugin marketplace add ./ --scope local
claude plugin install skill-workshop@gusmcgee --scope project
```

It loads from the working copy, so edits take effect at the next session or after
`/reload-plugins`.

## Three modes

| Mode | For | You see it |
|---|---|---|
| fix | A bug with a clear expected result | Only the short report at the end |
| improve | Making an existing skill better | The plan before any code, then the report |
| new | A plugin built from scratch | The design before any code, then the report |

Ask for what you want ("fix the exec bit on kb_index.py", "improve exam-prep", "start a new plugin
for X"). Each run keeps its state in `.dev-runs/<date>-<task>/` at the repo root, which git
ignores, so "continue the run" picks it up in a fresh session.

## What's in here

- `skills/skill-workshop/SKILL.md` is the skill: the modes, how to start and resume a run, and
  when to load each reference.
- `skills/skill-workshop/references/` holds the loop step by step, the briefs for every reviewer,
  critic and auditor, how to write a run's review workflow, the house style's judgment calls, the
  docs pipeline and how to add a plugin.
- `skills/skill-workshop/templates/review-workflow.js` is the skeleton a run fills in for its own
  review workflow, for the review rounds that fan out to many agents.
- `skills/skill-workshop/scripts/run.py` keeps the run's state, runs its gates and measures each
  pass; `check_house_style.py` checks the mechanical house-style rules.
- `evals/` has a cold-run case for a fix-mode run.

## License

MIT. See [LICENSE](LICENSE).
