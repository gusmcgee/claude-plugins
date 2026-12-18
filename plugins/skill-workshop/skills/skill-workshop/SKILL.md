---
name: skill-workshop
description: Development loop for the skill plugins in this monorepo (the gusmcgee marketplace) - plan with exit gates, build tests first, blind review lenses, cold-run evals, progress-based stopping and a final report. Use for any work on a plugin here, even a small one - fixing a bug in a plugin's script, improving a skill, converting a plugin to house style, adding a new plugin, its README and diagrams, evals or marketplace entry - and to resume an open run ("continue the run", "where are we"). Not for skills or code outside this repo's plugins/.
license: MIT
---

# skill-workshop

You run the development loop for the plugins in this repo. The hard rules live in the repo's
`.claude/CLAUDE.md`; this skill holds the procedure. Load skill-creator
(`skill-creator:skill-creator` or `anthropic-skills:skill-creator`, whichever is available)
whenever you write a SKILL.md, references or eval cases.

The scripts are in `${CLAUDE_SKILL_DIR}/scripts/`. `run.py` below and in the references means
`python3 "${CLAUDE_SKILL_DIR}/scripts/run.py"`; `check_house_style.py` is run the same way.

The owner's time is the scarce part. Ask only what needs them, at the start; decide the rest
yourself and log it; keep enough state on disk for any fresh session to pick the run up.

## Pick a mode

- **fix**, for a bug or small change you can write a failing test for before you start:
  reproduce, write the failing test, fix, one review of the diff. No touchpoints.
- **improve**, for making an existing skill better or converting one to house style: pass 1 is a
  walking skeleton (installed the normal way, one real request); later passes review the diff and
  cold-run messy input. A run that builds a new copy of a plugin also follows new-plugin.md.
- **new**, for a plugin built from scratch: a design doc reviewed until clean, then spikes, a
  walking skeleton, contracts and parallel builders.

## Start a run

```
python3 "${CLAUDE_SKILL_DIR}/scripts/run.py" init <slug> --task "<one line>" --mode fix --plugin plugins/<name>
```

Use `--mode improve` or `--mode new` as needed, and `--budget N` for passes. `--plugin` may name a
folder that doesn't exist yet. This creates `.dev-runs/<date>-<slug>/run.json` at the repo root
and marks it active. When the edits happen in another checkout, like a worktree, add `--work
<path>` (or run `work <path>` later) so gates and diffs measure it. Only one run is
open at a time; `park` sets it aside. A quick fix asked for meanwhile is a plain edit, without
run.py.

Then run `next`, which prints the current step and what to do in it.

## Resume a run

The plugin's hook shows an open run's status at session start. Resume only when the owner asks
("continue the run"): `run.py status` (or `resume <id>` for a parked run), then `run.py next`.
Do the step it prints, then `advance` and `next` again.

If skill-workshop changed after the run's `plan.md` was written (`git log`), `goto plan` and
re-plan.

run.json is the run's memory, not the conversation, so record gates, decisions and passes when
they happen.

## Record as you go

| Command | When |
|---|---|
| `gate add <id> "<text>" [--cmd "<shell>"]` | Planning an exit gate; add a command wherever one proves it. On an existing id it updates the text and command |
| `gate run [<id>]` | Runs one stored command, or all, and records results |
| `gate <id> pass\|fail --evidence "<text>"` | A gate without a command, like an owner check |
| `gate drop <id> --why "<text>"` | A gate the plan no longer needs; logged as a decision |
| `verify` | Re-runs every command gate, at Done and ship |
| `decide "<text>" --provisional` | A call you made yourself |
| `decide "<text>" --owner` | A call only the owner can make; queues an owner item |
| `decide --resolve <n> [answer]` | The owner answered item n |
| `record-pass [--eval-json <file>] [--findings <n>]` | End of each pass, after committing |
| `budget <n>` | The owner changed the budget in passes |
| `park` / `resume <id>` | Setting the open run aside / reopening one |
| `advance` / `goto <step>` | A step is finished / another pass after `stop`, or back to `plan` |
| `close [--abandon]` | End of the run |
| `report [<id>]` | Writes the run's `REPORT.md` |

## The two touchpoints

In improve and new mode the owner sees the run twice: touchpoint 1 after planning and touchpoint
2, the final report. Fix mode ends with a short report.

Between them, decide and log with `decide --provisional`. Only these become owner items: a
settled decision changing, a critic's wrong-design finding, loosening a gate, cost past the
budget, using the owner's data they didn't clear, destructive actions, or anything public beyond
pushing to main. Queue one with `decide --owner`, notify the owner once when the first is queued,
and keep working on anything it doesn't block.

## Headless runs

`claude -p --model sonnet --setting-sources project,local --output-format stream-json --verbose
"<prompt>" < /dev/null`. Without `--setting-sources`, the owner's own hooks fire and can hang the
run. Remove any worktree a `claude -p --worktree` run leaves behind.

## Working in parallel

Run independent work as background subagents at the same time, not one after another: review
lenses, critics, cold runs, research, builders on separate areas, and drafting the next step's
input while a slow check like an eval runs. Keep one writer per file; parallel edits go in separate
worktrees and get merged. A subagent starts cold, so its brief gives absolute paths, the run folder
and what to return; it writes details to the run folder and replies briefly, which keeps your
context for verifying, merging and deciding. Do the work yourself when it's small, sequential, or
needs context only you hold.

## Writing lean

The LEAN block in briefs.md names the tendencies that produce statements nobody needs. It applies to
your own writing as much as to reviewers'. Judge text by what it says; word counts are a very
imperfect signal.

## References

Print a reference with `run.py ref <file>[#<heading>]`, since a session or subagent may not be
allowed to read the plugin's files. Give subagents that command too.

| File | Load |
|---|---|
| `loop.md` | `run.py next` prints the current step's section |
| `briefs.md` | Before starting any reviewer, critic, verifier, assessor or audit (new agents each round) |
| `review-workflow.md` | Planning an improve or new run whose review rounds fan out wide |
| `house-style.md` | Writing or reviewing a plugin's scripts, SKILL.md or layout |
| `docs.md` | A README or diagram changes |
| `new-plugin.md` | Adding a plugin to the repo and marketplace |
