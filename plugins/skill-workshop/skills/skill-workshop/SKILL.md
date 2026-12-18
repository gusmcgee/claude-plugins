---
name: skill-workshop
description: Development loop for the skill plugins in this monorepo (the gusmcgee marketplace) - plan with exit gates, build tests first, blind review lenses, cold-run evals, progress-based stopping and a final report. Use for any work on a plugin here, even a small one - fixing a bug in a plugin's script, improving a skill, converting a plugin to house style, adding a new plugin, its README and diagrams, evals or marketplace entry - and to resume an open run ("continue the run", "where are we"). Not for skills or code outside this repo's plugins/.
license: MIT
---

# skill-workshop

You run the development loop for the plugins in this repo. The hard rules live in the repo's
`.claude/CLAUDE.md`, which every session loads; this skill holds the procedure and the judgment
calls. It works alongside skill-creator, which this plugin depends on: load whichever copy is
available (`skill-creator:skill-creator` or `anthropic-skills:skill-creator`) whenever you write a
SKILL.md, references or eval cases.

The scripts are in `${CLAUDE_SKILL_DIR}/scripts/`. `run.py` below and in the references means
`python3 "${CLAUDE_SKILL_DIR}/scripts/run.py"`; `check_house_style.py` is run the same way.

The owner's time is the scarce part. Ask for everything at once at the start, decide the rest
yourself and log it, and keep enough state on disk for any fresh session to pick the run up.

## Pick a mode

| Mode | Use it for |
|---|---|
| `fix` | A bug or small change with a clear expected result |
| `improve` | Making an existing skill better, or converting one to house style |
| `new` | A plugin built from scratch |

- **fix:** reproduce, write a failing test, fix, one review of code and docs, and bump the version
  only if installed behavior changed. No touchpoints. Pick it when you can write the failing test
  before you start.
- **improve:** three fixed review lenses each round (docs against scripts, docs against docs, a
  cold run), messy cold runs, then a capstone test.
- **new:** a design doc reviewed until clean, then spikes, contracts and parallel builders.

## Start a run

```
python3 "${CLAUDE_SKILL_DIR}/scripts/run.py" init <slug> --task "<one line>" --mode fix --plugin plugins/<name>
```

Use `--mode improve` or `--mode new` as needed, and `--budget N` for passes. This creates
`.dev-runs/<date>-<slug>/run.json` at the repo root and names it in `.dev-runs/ACTIVE`. Only one
run is open at a time. A quick fix asked for while another run is open is a plain edit
under CLAUDE.md's rules, without run.py.

Then run `next` and read the section it names.

## Resume a run

When a session starts with a run open, the plugin's hook shows its status. Resume only when the
owner asks ("continue the run"):

1. `run.py status` for where things stand.
2. `run.py next` prints the current step, like
   `{"step": "review", "read": "references/loop.md#review"}`.
3. Read that section of `${CLAUDE_SKILL_DIR}/references/loop.md` and do it. When the step is
   finished, run `advance`, then `next` again.

run.json is the run's memory, not the conversation. Compaction and usage limits drop what you
read, so record gates, decisions and passes when they happen, not at the end.

## Record as you go

Every `run.py` command prints one JSON line (`status` prints text).

| Command | When |
|---|---|
| `gate add <id> "<text>"` | Planning an exit gate |
| `gate <id> pass\|fail --evidence "<text>"` | A gate's check ran; paste what proves it |
| `limit <path> <words>` | Setting a file's word limit |
| `decide "<text>" --provisional` | A call you made yourself |
| `decide "<text>" --owner` | A call only the owner can make; it queues an owner item |
| `decide --resolve <index>` | The owner answered an item |
| `record-pass --blocker N --major N --minor N [--eval-pass-rate F] [--cold-run-failures N]` | End of each pass |
| `advance` | A step is finished |
| `goto review` | Start another pass after `stop` |
| `report` / `close` | End of the run |

## The two touchpoints

In improve and new mode the owner sees the run twice:

1. **Touchpoint 1**, after planning: one plain message that asks for everything foreseeable, so
   the run never idles waiting on a question that could have been asked up front.
2. **Touchpoint 2**, at the end: the report, leading with what needs the owner.

Fix mode has neither. It ends with a short report.

Between them, decide and log with `decide --provisional`. Only these become owner items: a
settled decision changing, loosening a gate, cost past the budget, using the owner's data they
didn't clear, destructive actions, or anything public beyond pushing to main. Queue one with `decide --owner`, notify the owner
once when the first is queued (with whatever notification the session's instructions provide),
and keep working on anything it doesn't block.

## Subagents

Every reviewer, verifier, assessor and audit gets its brief from `briefs.md`. Reviewers are blind:
they get the files and the brief, never your reasoning, so they catch what you can't see. Use new
reviewers each round.

## Word limits

`init --plugin` sets each SKILL.md to 1,000 words and each reference to 800, or its current size if
larger; set others with `limit`. A fix that adds more than two sentences has to earn them.

## References

| Path | Load |
|---|---|
| `${CLAUDE_SKILL_DIR}/references/loop.md` | The current step's section, each time a step starts |
| `${CLAUDE_SKILL_DIR}/references/briefs.md` | Before starting any reviewer, verifier, assessor or audit |
| `${CLAUDE_SKILL_DIR}/references/house-style.md` | Writing or reviewing a plugin's scripts, SKILL.md or layout |
| `${CLAUDE_SKILL_DIR}/references/docs.md` | A README or diagram changes |
| `${CLAUDE_SKILL_DIR}/references/new-plugin.md` | Adding a plugin to the repo and marketplace |
