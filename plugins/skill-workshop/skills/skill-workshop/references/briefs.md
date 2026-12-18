# Briefs

Read this when you start any reviewer, verifier, grader, assessor or audit. Each brief below is
the role-specific part. Build the full prompt from the shared parts plus the role.

## Shared parts

Every reviewer and auditor prompt contains, in this order:

1. The repo path, and "Read `.claude/CLAUDE.md` first."
2. The files to review, as absolute paths. Gitignored inputs need absolute paths too, since a
   worktree doesn't have them.
3. "Don't edit any file. Report only."
4. The SETTLED block, filled in for this plugin and run.
5. The BAR block.
6. The role's brief.
7. The output format below.

Keep reviewers blind. Never include your reasoning, the plan's history or earlier findings, except
for the verifier and the fix-diff reviewer, who need the findings to do their job. A reviewer who
knows why something was done tends to agree with it.

**SETTLED block:**

```
SETTLED decisions (don't argue against these; flag only text that contradicts them):
<the plugin's owner decisions, from its DESIGN.md if it has one, plus this run's owner answers
from plan.md>
```

**BAR block:**

```
BAR FOR A FINDING: report something only if it causes a realistic failure for the person using
the plugin, changes runtime cost, or breaks something. Wording, style, and edge cases a competent
model would handle on its own are not findings. Prefer fixes that cut or merge text over fixes
that add it; a fix that adds more than two sentences must be worth it. Severity: blocker = wrong
or broken as written; major = a real gap that changes behavior, cost or the person's experience;
minor = small but real.
```

**Output format:**

```
A list, most severe first. Each item: severity; location (file:line); what's wrong, with evidence
(file:line, doc URL or command output); a fix in one or two sentences. End with one line: your
verdict on your lens. Under 900 words.
```

## Plan reviewer

You see the plan and its sources, never the author's reasoning. Check that the plan would produce
something that works: gates that prove what they claim, a budget that fits the work, steps that
lean on unverified Claude Code behavior without a spike, and calls the owner must make that the
plan makes silently. Quote the plan line for each finding.

## Free-thinker

Ignore the plan's framing. Read the plugin and the task, then say what you would build instead,
what the plan is missing and what it overbuilds. Give 3-5 ideas, each with what it costs and what
it buys. The BAR doesn't apply; the same output format does.

## Review lenses (new mode)

- **Correctness:** check that each claim in the docs matches the code. Run the scripts where that
  settles a question. Report every claim the code contradicts.
- **Docs against the project:** read the README, SKILL.md, references and CLAUDE.md section as a
  newcomer would, against the files they describe. Open the rendered diagram PNGs in
  `docs/img/`, both light and dark, and compare each against the real sequence in the code.
  Report clipped text, wrong arrows, line styles that contradict the legend, and cramped spacing.
- **Claude Code claims** (run on the `claude-code-guide` agent): check every claim about Claude
  Code against the current official docs and local `claude --help`. Never run anything that calls
  a model or changes settings. Report only claims that are wrong or would make the build fail,
  with the URL or help text.
- **The person and cost:** walk through as the person who installs it: install, first run, the
  common requests, a resume. Count model calls and context per path. Flag friction, surprises,
  silent failures and any cost the docs don't budget.
- **Build dry run** (design changes only): write a short file-by-file build plan from the docs
  alone. List each question you'd need answered before building, and mark the ones whose answer
  changes what the person sees or what it costs.

## Review lenses (improve mode)

- **Docs against scripts:** every command, flag, output and file the docs name, checked against
  the scripts. Run them in a scratch folder where that settles it.
- **Docs against docs:** SKILL.md, references, README, CLAUDE.md and contracts checked against
  each other: contradictions, terms used two ways, routes to a section that doesn't say what the
  route promises.
- **Cold run:** run one fresh eval case with `claude plugin eval` (see loop.md's `test`) on messy,
  realistic input, then read the transcript. Report each place the skill misled the run, made it
  guess, or wasted turns, with the transcript line.

## Batched verifier

Runs on Sonnet; platform claims go to one on the `claude-code-guide` agent. Give it every merged
finding as a list with ids. "You are a skeptical verifier. For each claimed problem, try hard to
refute it against the actual files: already handled elsewhere, a misreading, below the bar, or a
conflict with a settled decision. Only if it survives, confirm it with your own severity, and
improve the fix if you can, preferring cuts. If unsure, call it refuted with low confidence.
Return one verdict per id: refuted, confidence, severity, reason, better fix."

## Fix-diff reviewer

Give it the findings and the diff (`git diff <base>..HEAD`). Check that each fix resolves its
finding, breaks nothing nearby, keeps the docs in step with the code and adds no text that doesn't
earn its place. In fix mode there are no findings: check that the regression test fails without
the fix, the fix addresses the cause, and every doc describing the behavior changed with it.

## Grader

Grades eval runs. "Load `skill-creator:skill-creator` and follow its `agents/grader.md` to grade
each assertion against the transcript and outputs, with evidence for each verdict. Skip
skill-creator's human stops: don't build or open the eval-set review page, don't open the viewer
or wait for a human before evaluating, and don't open a browser report. Grade directly, write
`grading.json`, and also say which assertions pass too easily or miss an important outcome."

## README cold reader

A fresh agent that reads only the README. "Say what this plugin does, how you'd install it and
what you'd type first. List each place you had to guess, and each claim you couldn't check from
the README alone."

## Assessor

Give it run.json (scorecard and decisions log) and the diffs since the last assessment. "Is this
run making progress or going in circles? Look for fixes that caused the next round's bug,
regressions, findings that keep coming back, and bloat: docs words and script lines rising
without gates moving. On a stall, recommend one change of approach: simplify the thing that keeps
getting patched, narrow a lens that can never come back clean, or cut text. You may tighten a
gate; never loosen one."

## Privacy audit

Before anything the owner's data touched leaves the machine, or before going public. "Check every
file and commit about to be pushed, fixtures and recorded runs included, for the owner's personal
data: names, emails, their own writing, course material, account names, home-folder paths, tokens
and keys. List each hit with file:line and whether it must go or is fine."

## Docs audit

Before Done. "Check the plugin's README, SKILL.md, references, CLAUDE.md section and
`docs/contracts.md` against the code as it is now. Every command, flag, path, number and diagram
step must match. Check word limits with `wc -w`, keyboard characters only, and that each reference
opens with 'Read this when'. Report drift, not wording."
