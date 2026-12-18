# The loop, step by step

Read this when `run.py next` names a step. Read only that step's section, then do it. `run.py`
and `check_house_style.py` are in the scripts folder SKILL.md names.

A pass is one round of review and test, closed by `record-pass`.

**Headless runs:** `claude -p --model sonnet --setting-sources project,local --output-format
stream-json --verbose "<prompt>" < /dev/null`. Without `--setting-sources`, the owner's own hooks
fire and can hang the run. Remove any worktree a `claude -p --worktree` run leaves behind.

## plan

1. Read the plugin first: README, SKILL.md, references, and `DESIGN.md` and `docs/contracts.md`
   if it has them. In improve mode, also read how the skill is really used (its session
   transcripts under `~/.claude/projects/`, the folders it works in) if the owner has cleared
   that, else ask at touchpoint 1. Real requests become gates and eval cases.
2. Write `plan.md` in the run folder: the owner's request as they gave it, what changes and why,
   the files touched, the settled decisions, an owner-data line (which of their data is cleared;
   the default is public or made-up data), and the exit gates. Add each gate with `gate add`, with
   `--cmd` wherever a command proves it. Gates cover the cheap checks in `implement`, as command
   gates `tests`, `types`, `style` and `validate`, the tests to add, cold-run cases with answer
   keys, the docs touched, word limits per file (`limit`), and the budget in passes.
3. In new mode the plan is the plugin's `DESIGN.md`, reviewed with the new-mode lenses until a
   round finds only wording.
4. Before touchpoint 1, spike any Claude Code behavior the plan leans on with headless runs in a
   scratch folder. Record each command, result and permission denial in the run's `spikes.md`.
5. In improve mode a blind plan reviewer checks the plan; in new mode step 3's review replaces it.
   The critics review it too. Fix what passes the bar, and keep their wrong-design findings for
   touchpoint 1.
6. Draft the run's review workflow, if it needs one (review-workflow.md).

## touchpoint-1

Send one plain message of about 400 words, with a concrete example of what the person using the
plugin will see. Ask only calls that are hard to reverse, depend on taste, or need consent. Every
other call gets one line, "I'll do X unless you say otherwise", and goes in the report.

- the plan and its gates (link `plan.md`), and the budget in passes
- consent for Peekaboo, if the plan checks anything on screen
- which of the owner's data may be used
- each wrong-design finding, with its cheap test

While the owner is there, make the edits under `.claude/`, which prompt every time:

- the run's review workflow, if any
- the permission allowlist in `.claude/settings.local.json`: every cheap-check command in
  `implement`, plus `claude -p`, `claude plugin eval`, run.py, and `git commit`, `merge`, `push`
  and `worktree`
- anything else under `.claude/` the plan needs

Offer a `/goal` line whose gates make Claude print the evidence, like `/goal run
2026-12-18-exam-prep is done: run.py verify passes and REPORT.md exists`.

While waiting, do independent work: spikes, fixtures, test scaffolding. Put the answers in
`plan.md`, where the review workflow reads them, and close each item with
`decide --resolve <n> "<answer>"`.

## spikes

New mode only, before any builder starts. Run the spikes `DESIGN.md` calls for: headless runs, and a
Peekaboo check of a real prompt only with consent. Record each in `spikes.md`. A spike that changes
cost, what the person sees or a settled decision becomes an owner item; keep building the parts it
doesn't touch.

## implement

1. Commit first. Project settings set `worktree.baseRef: "head"`, so worktrees branch from that
   commit. Each builder confirms it with `git merge-base --is-ancestor <commit> HEAD` and stops if
   it fails. When the run works on skill-workshop itself, edit in a worktree, point the run at it
   with `run.py work <path>`, and merge into the main checkout only at `ship`, so the session keeps
   loading the last good version.
2. Where scripts share formats, write the contracts first in the plugin's `docs/contracts.md`:
   every command's input and output, and every shared file format.
3. In improve and new mode, build a walking skeleton first: the smallest version that runs end to
   end, as the installed run in `test` on one real request, plus any live check the owner agreed
   to. Then run the critics on what it showed.
4. Run builders in parallel, one per independent area, each in its own worktree. Each brief names
   the files the builder owns and pastes the rules it needs from CLAUDE.md and house-style.md, plus
   the LEAN block. It also gives absolute paths to any gitignored inputs.
5. Tests come first, and every bug gets a failing regression test before its fix.
6. Before merging a branch, run the cheap checks with `gate run <id>` for each of these gates.
   The eval gate runs in `test`, not here:
   - `tests`: `python3 -m unittest discover -s plugins/<name>/tests -t plugins/<name>`, and the
     same with `/usr/bin/python3`
   - `types`: `pyright` from the repo root
   - `style`: `check_house_style.py plugins/<name>`
   - `validate`: the three `claude plugin validate --strict` commands in CLAUDE.md
7. Merge, then run the cheap checks again on the result.

## review

Mid-run passes start two subagents directly: a diff reviewer over the diff since the last pass,
and the cold run. A finding counts only if a command or transcript line reproduces it. Once a
mid-run pass comes back clean, the next pass runs the mode's full lenses (briefs.md), through the
run's review workflow if it has one (review-workflow.md).

- **fix mode:** one diff reviewer over the code and docs diff. Check its findings against the
  files yourself, fix the confirmed ones, run `record-pass`, then `advance` to `report`.

In new and improve mode, merge duplicates, drop what's below the bar and verify what a command
doesn't already reproduce (the workflow does this for its rounds). Then:

1. Fix what survived under the LEAN block (briefs.md). Text a fix adds names the gate or
   transcript line it answers.
2. Have one diff reviewer check the fixes.

## test

**Every pass:** the cheap checks, plus one cold run on a small slice, like 2-3 documents. In
improve mode the review's cold run is that run.

**Once review comes back clean, the full gate:**

- varied cold runs on public or web data, with answer keys the tester never sees, and no famous
  texts the model has memorized
- maintenance and handoff runs, for skills whose state outlives a session
- one installed run: headless, in a scratch folder, with the plugin installed the normal way, so
  it meets the real plugin loading and permission prompts
- a README cold reader (briefs.md)
- the trigger eval: skill-creator's `scripts/run_eval.py` once with `--model sonnet`, run from the
  repo root. Run it again only if the description changes. If you tune the description with its
  `run_loop.py`, pass `--report none`.

**Cold runs** are `claude plugin eval` cases, in the plugin's `evals/`:

```
env -u ANTHROPIC_API_KEY claude plugin eval plugins/<name> --case <glob> --ablation none --runs 1 --no-publish --trust-plugin --model sonnet --scaffold --allow-tools Bash Write Edit Agent --json <file>
```

Unsetting `ANTHROPIC_API_KEY` keeps runs on the subscription. Raise each case's `max_turns` and
`timeout_seconds` past the defaults (10 turns, 300 seconds). Pass the `--json` file to
`record-pass --eval-json`. Keep the same cases from pass to pass: the eval flags compare passes
only when the case set matches. A plugin with `dependencies` won't load in the sandbox unless each
one is copied into the case's gitignored `.deps/` folder and listed in its `plugins` field
(`["../..", ".deps/<name>"]`); links outside the plugin folder are refused. Copy it from
`~/.claude/plugins/marketplaces/<marketplace>/plugins/<name>` before the first run in a clone.

**A new check or audit** runs on known-good fixtures first. Drop it if it flags them.

**After a failure,** fix it, then rerun the failed items plus fresh cold runs, so the fix isn't
fitted to the cases that found it, and the whole gate once more before Done. Go back to `plan`
only if a plan decision breaks, and then only that decision goes to the owner.

## stop

Commit in the work checkout, then run `record-pass --eval-json <file>`. It reruns the command
gates, measures words, changed files and the eval's pass rate, turns, cost and duration, and
prints `flags` and a verdict. Progress means a command gate newly passing, or a better eval rate;
manual gates and gates added this pass don't count.

- **first or improved:** if not Done, start the next pass with `goto review`.
- **uncommitted:** you skipped the commit; those changes count toward the next pass. Commit now.
- **no_gate_progress** alone: carry on. A second pass without progress comes back `stalled`.
- **A growth, churn, eval or cost flag,** or every third pass: run the assessor (briefs.md) and
  act on what it finds.
- **over_limit:** a signal, not a verdict. The assessor decides whether the added words carry
  something needed; if so, raise the limit with `limit` and log why with `decide --provisional`.
- **stalled** (two passes with no gate or eval progress): run the
  assessor and the critics, and log the change of approach with `decide --provisional`.
- **Escalate** with `decide --owner` if the new approach stalls too. When the budget runs out,
  start no new pass; queue an owner item.
- **Done:** `run.py verify` passes and the last review, with the full lenses, found only wording.
  A lens that didn't return (the workflow lists it in `missing`) isn't clean: run it again. Then
  `advance`.

## ship

1. Trim each skill file the run touched: delete text that restates another file, history,
   rationale longer than its rule, and edge cases a competent model handles. Then rerun `verify`
   and one cold run.
2. Run the critics once more.
3. Bump `version` in plugin.json if installed behavior changed, as CLAUDE.md says.
4. Run `run.py verify`, mark the manual gates with their evidence, then `run.py close`, which
   refuses while any gate isn't passing.
5. Run the privacy audit (briefs.md) when it applies.
6. Merge the run's branches into `main` and push.

## report

1. In fix mode, `run.py close` first; ship closed the others. Then `run.py report`, which writes
   `REPORT.md` in the run folder.
2. In improve and new mode this is touchpoint 2. Lead the message with:
   - open owner items
   - touchpoint 1's defaults and the 3-5 provisional decisions most likely to be reversed
   - anything needing the owner's eyes, like a rating pass on 10-15 outputs of a taste-dependent
     skill

   Then give a short summary and the path to `REPORT.md`.
3. In fix mode, run the privacy audit when it applies, merge and push the commit to `main`, then
   report in a few lines: what broke, the test that shows it, the fix, and whether the version
   changed.

## reproduce

Fix mode. Run the failing command yourself and see the bug as reported. Then write a regression
test in the plugin's `tests/` that fails for that reason. Add gates for it, with commands: the
test fails before the fix and passes after, unittest passes on both Pythons, and validate passes
if a manifest changes.

If it won't reproduce, tell the owner what you tried and close with `run.py close --abandon`.

## fix

Fix mode. Make the smallest change that makes the test pass, and fix the cause, not the symptom.
On skill-workshop itself, work in a worktree as in `implement` and merge at `report`. Update every
doc that describes the changed behavior in the same commit, `docs/contracts.md` included, and bump
the version if installed behavior changed. Run the gates with `gate run`, and commit.
