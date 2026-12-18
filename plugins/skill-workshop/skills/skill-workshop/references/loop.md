# The loop, step by step

Read this when `run.py next` names a step. Read only that step's section, then do it. `run.py`
below means `python3 "${CLAUDE_SKILL_DIR}/scripts/run.py"`.

A pass is one round of review and test, closed by `record-pass`. Steps only move forward, so
after the first pass the run stays at `stop`, and each later pass follows `review` and `test` from
there.

## plan

1. Read the plugin first: README, SKILL.md, references, `DESIGN.md` and `docs/contracts.md` if it
   has them, and its section of `.claude/CLAUDE.md`.
2. Write `plan.md` in the run folder: what changes and why, the files touched, and the exit gates.
   Add each gate with `gate add`. Gates cover the tests to add, cold-run cases with answer keys,
   the docs touched, word limits per file (`limit`), and the budget in passes. Word each gate so
   its evidence can be printed: "unittest passes on python3 and /usr/bin/python3", not "tests are
   fine".
3. In new mode the plan is the plugin's `DESIGN.md`, reviewed with the new-mode lenses plus a dry
   run (`review` below) until a round finds only wording.
4. Run cheap spikes on any Claude Code behavior the plan leans on, before touchpoint 1. Use
   `claude -p --model sonnet --output-format stream-json --verbose "<prompt>"` in a scratch
   folder, and record the command, the result and any permission denials in the run folder's
   `spikes.md`. A plan built on a guess about the platform fails late and expensively.
5. A blind plan reviewer checks every plan (briefs.md). A structural change, like a new script, a
   new state file or a changed flow, also gets a free-thinker. Fix what passes the bar, and keep
   the owner calls they flag for touchpoint 1.

## touchpoint-1

Send one plain message with a concrete example of what the person using the plugin will see. Ask
for everything foreseeable at once. Each question asked later can leave the run idle for hours.

- the plan and its gates (link `plan.md`)
- the budget in passes
- consent for Peekaboo, if the plan checks anything on screen
- which of the owner's data may be used; default to public or made-up data
- each owner call a reviewer flagged, as a plain question with an example

While the owner is there, also write:

- the run's permission allowlist in `.claude/settings.local.json`: `claude -p`, `claude plugin
  eval`, `run.py`, both unittest runs and `git worktree`
- any other edits under `.claude/` the plan needs. Those are protected paths that prompt every
  time, so make them now and not at 3 a.m.

Offer a `/goal` line whose gates are worded so Claude prints the evidence, for example: `/goal
run 2026-12-18-exam-prep is done: run.py status shows every gate passing with evidence, and
REPORT.md exists`.

While waiting, do independent work: spikes, fixtures, test scaffolding. When the owner answers,
note the answers in `plan.md` and close each item with `decide --resolve`.

## spikes

New mode only, after approval and before any builder starts. Run the spikes `DESIGN.md` calls for
on real Claude Code behavior: headless `claude -p` as in `plan`, and a Peekaboo check of a real
prompt only with consent. Record each in `spikes.md` with the command, the result and any denials.

A spike that changes cost, what the person sees or a settled decision becomes an owner item. Keep
building the parts it doesn't touch.

## implement

1. Commit first. Project settings set `worktree.baseRef: "head"`, so worktrees branch from that
   commit. Each builder confirms it with `git merge-base --is-ancestor <commit> HEAD` and stops if
   it fails.
2. Where scripts share formats, write the contracts first in the plugin's `docs/contracts.md`:
   every command's input and output, and every shared file format.
3. Run builders in parallel, one per independent area, each in its own worktree. Each brief names
   the files the builder owns and pastes the rules it needs from CLAUDE.md and house-style.md. It
   also gives absolute paths to any gitignored inputs, since a worktree doesn't have them.
4. Tests come first, and every bug gets a failing regression test before its fix.
5. Before merging a branch, run the cheap checks:
   - `python3 -m unittest discover -s plugins/<name>/tests -t plugins/<name>`, and the same with
     `/usr/bin/python3`
   - `pyright` from the repo root
   - `python3 "${CLAUDE_SKILL_DIR}/scripts/check_house_style.py" plugins/<name>`
   - the three `claude plugin validate --strict` commands in CLAUDE.md
6. Merge, then run the cheap checks again on the result.

## review

Every pass. Start new reviewers each round, blind and in parallel, each with its brief from
briefs.md.

- **new mode:** correctness; docs against the project, including the rendered diagram PNGs in light
  and dark mode; Claude Code claims, on the `claude-code-guide` agent; the person's experience
  and cost; and a build dry run when the design changed.
- **improve mode:** docs against scripts, docs against docs, and a cold run.
- **fix mode:** one fix-diff reviewer over the code and docs diff.

Then:

1. Merge duplicate findings yourself, and drop anything below the bar.
2. Send all the survivors to one batched verifier on Sonnet. Platform claims go to one on the
   `claude-code-guide` agent.
3. Fix what's confirmed.
4. Have one fix-diff reviewer check the fixes.

Keep the counts of confirmed findings by severity for `record-pass`. A change to `DESIGN.md`
also follows the plugin's own review rule, if CLAUDE.md gives it one.

In fix mode, run `record-pass` with those counts, then `advance` to `report`.

## test

**Every pass:** the cheap checks, plus one cold run on a small slice, like 2-3 documents instead of
a whole course.

**Once review comes back clean, the full gate:**

- varied cold runs on public or web data, with answer keys the tester never sees. Famous texts
  make weak tests, because the model has them memorized.
- maintenance and handoff runs, for skills whose state outlives a session
- one installed run under normal permissions
- a README cold reader (briefs.md)
- the trigger eval: skill-creator's `scripts/run_eval.py` once, run from the folder skill-creator
  reports as its base directory. Run it again only if the description changes. If you tune the
  description with its `run_loop.py`, pass `--report none`.

**Cold runs** are `claude plugin eval` cases, in the plugin's `evals/`:

```
env -u ANTHROPIC_API_KEY claude plugin eval plugins/<name> --ablation none --model sonnet --scaffold --allow-tools Bash,Write,Edit --case <glob>
```

`--ablation none` loads only the plugins a case lists, and no user settings, CLAUDE.md, memory or
personal skills, so a same-named personal skill can't interfere. Unsetting `ANTHROPIC_API_KEY`
keeps runs off an API key's bill. Fixtures come in through `context.add_dirs` or a scaffold script.
Each case raises `max_turns` and `timeout_seconds` past the defaults of 10 turns and 300 seconds.

**The installed run** is plain `claude -p --model sonnet` in a scratch folder, with the plugin
installed the normal way. It's meant to see the real environment, permission prompts included.

**Grading** is done by a separate grader subagent (briefs.md), never by you.

**A new check or audit** runs on known-good fixtures first. Drop it if it flags them.

**After a failure,** fix it, then rerun the failed items plus fresh cold runs, so the fix isn't
fitted to the cases that found it. Run the whole gate once more before Done. Go back to `plan`
only if a plan decision breaks, and then only that decision goes back to the owner.

## stop

Run `record-pass` with the pass's confirmed findings, eval pass rate and cold-run failures. It
prints a verdict. Then run `status` so `STATUS.md` stays current.

- **improved:** if not Done, start the next pass with `goto review`.
- **stalled** (two passes with no improvement, or a file over its word limit), or every third pass:
  run the assessor (briefs.md). On a stall it changes the approach: simplify the thing that keeps
  getting patched, narrow a lens that can never come back clean, or cut text. Log the change with
  `decide --provisional`.
- **Gates:** the assessor may tighten a gate. Loosening one is an owner item.
- **Escalate** with `decide --owner` only if the new approach stalls too, or the budget runs out.
- **Done:** every gate passes with evidence, the last review found only wording, and the docs audit
  (briefs.md) is clean. Then `advance`.

## ship

1. Bump `version` in plugin.json if installed behavior changed. knowledge-base also bumps its
   SKILL.md `metadata.version`.
2. Run the three `claude plugin validate --strict` commands from CLAUDE.md.
3. Run the privacy audit (briefs.md) before pushing anything the owner's data touched, and before
   anything goes public.
4. Merge the run's branches into `main` and push. When the run works on skill-workshop itself,
   edit in a worktree and merge only here, so the session keeps loading the last good version.

## report

1. `run.py report` writes `REPORT.md` in the run folder: owner items first, then provisional
   decisions newest first, gates with evidence, and the scorecard.
2. In improve and new mode this is touchpoint 2. Lead the message with:
   - open owner items
   - the 3-5 provisional decisions most likely to be reversed
   - anything needing the owner's eyes. For a taste-dependent skill, that's one viewer review or
     a rating pass on 10-15 outputs.

   Then give a short summary and the path to `REPORT.md`.
3. In fix mode, push the commit to `main`, then report in a few lines: what broke, the test that
   shows it, the fix, and whether the version changed.
4. `run.py close`.

## reproduce

Fix mode. Run the failing command yourself and see the bug as reported. Then write a regression
test in the plugin's `tests/` that fails for that reason. Add gates for it: the test fails before
the fix and passes after, unittest passes on both Pythons, and validate passes if a manifest
changes.

If it won't reproduce, tell the owner what you tried and close with `run.py close --abandon`.

## fix

Fix mode. Make the smallest change that makes the test pass, and fix the cause, not the symptom.
Update every doc that describes the changed behavior in the same commit, `docs/contracts.md`
included. Bump the version only if installed behavior changed. Run the cheap checks, record each
gate with its evidence, and commit.
