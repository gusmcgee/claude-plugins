# Briefs

Read this when you start any reviewer, critic, verifier, assessor or audit. Each brief is the role's
part: add the shared parts. Agents in the run's review workflow read both from this file instead.
Verifiers run on Sonnet (the Agent tool's `model: "sonnet"`); every other role uses the session's
model.

## Shared parts

Every prompt contains, in this order:

1. The repo path, and "Read `.claude/CLAUDE.md` first."
2. The files to review, as absolute paths, gitignored inputs included, since a worktree doesn't
   have them.
3. "Don't edit any file. Report only."
4. The owner-data line from `plan.md`: which of the owner's data the agent may read. Everything
   else of theirs is off-limits.
5. The SETTLED block, filled in for this plugin and run.
6. The role's brief.
7. Except for critics, the BAR block and the output format below.
8. The LEAN block, which builders and fixers also get.

Keep agents blind: never include your reasoning, the plan's history or earlier findings, except
for the verifier and the diff reviewer, who need the findings, and critics, who may get earlier
critiques to check, not to repeat.

**SETTLED block:** "SETTLED decisions (don't argue against these; flag only text that contradicts
them):", then the plugin's owner decisions, from its DESIGN.md if it has one, and this run's from
plan.md.

**BAR block:**

```
BAR FOR A FINDING: report something only if it causes a realistic failure for the person using
the plugin, changes runtime cost, or breaks something. Wording, style, and edge cases a competent
model would handle on its own are not findings. Severity: blocker = wrong or broken as written;
major = a real gap that changes behavior, cost or the person's experience; minor = small but real.
```

**LEAN block:**

```
LEAN: models tend to write statements nobody needs: restating what another file says, explaining
what the reader already knows, rationale longer than its rule, hedges, history and edge cases a
competent model handles. They also tend to rate longer text as better and to answer feedback by
adding text. Every sentence should carry something the reader needs; include the details that
matter and leave out the rest. Add text when it carries something needed. When two copies
disagree, delete one.
```

**Output format:**

```
A list, most severe first. Each item: severity; location (file:line); what's wrong, with evidence
(file:line, doc URL or command output); a fix in one or two sentences. End with one line: your
verdict on your lens.
```

## Prior art

Find what already does this plugin's job, before the plan settles. Look in this repo's other
plugins, the installed marketplaces under `~/.claude/plugins/marketplaces/` (official skills
included), and the open internet: any open-source repo or tool that does part of the job, not only
Claude skills and MCP servers. Search GitHub directly (`gh search repos "<terms>" --sort stars`)
as well as the web, read the best READMEs, and note stars and last activity. Keep queries generic:
never put the owner's names, places or data in one. Write `prior-art.md` in the run folder: each
relevant find, what to borrow, whether to reuse it instead of building, and any overlap with the
repo's own plugins in plain terms for the owner.

## Plan reviewer

Give it the plan and its sources. Check for gates that prove what they claim, a budget that fits the
work, steps that lean on unverified Claude Code behavior without a spike, and calls the owner must
make that the plan makes silently.

## Critics

Four critics, one per vantage point. Each gets the plugin and `plan.md`, whose first part is the
task: the owner's request as they gave it. "Ignore the plan's framing, but not its SETTLED
decisions. From your vantage point, name the 1-3 decisions most likely to be wrong, most likely
first. For each: the decision, what you'd build instead, what it costs, what it buys, a cheap test
that would settle it, and whether it's wrong-design (the plugin or the run should change shape).
Reply with the list." Save each reply in the run folder as `critic-<vantage point>.md`.

- **The vehicle:** is each part carried by the right thing: skill text, script, workflow or hook?
- **The product:** does it do the job for the person using it, in real use?
- **The simplest version:** what would a tenth of it look like, and what would be lost?
- **Missing safeguards:** what fails silently, gets gamed or drifts, and what cheap check would
  catch it?

## Review lenses

New mode runs correctness, docs, Claude Code claims, the person and cost, and a build dry run when
the design changed. Improve mode runs correctness, docs, a cold run, and the person and cost, fed
the run's usage findings when it has them.

- **Correctness:** every command, flag, output and file the docs name, checked against the code.
  Run scripts in a scratch folder to settle it.
- **Docs:** README, SKILL.md, references, CLAUDE.md section and contracts, read as a newcomer
  would, against each other and the files they describe: contradictions, terms used two ways,
  routes to a section that doesn't deliver. Also the rendered diagram PNGs (docs.md), keyboard
  characters only, each reference opening with "Read this when", and, as a list for the run to
  decide on, passages repeated across the skill's files.
- **Claude Code claims** (on the `claude-code-guide` agent): every claim about Claude Code,
  checked against the current docs and local `claude --help`, running nothing that calls a model
  or changes settings.
- **The person and cost:** walk through as the person who installs it: install, first run, the
  common requests, a resume. Count model calls and context per path. Flag friction, surprises,
  silent failures and any cost the docs don't budget.
- **Build dry run:** write a short file-by-file build plan from the docs alone. List the questions
  you'd need answered first, marking those that change what the person sees or pays.
- **Cold run:** run one fresh eval case (loop.md's `test`) on messy, realistic input, then read the
  transcript. Report each place the skill misled the run, made it guess, or wasted turns, with the
  transcript line; any grader that passes too easily; and any text the skill writes for people that
  says what they don't need or misses what they do.

## Batched verifier

Give it every merged finding with ids. "You are a skeptical verifier. Try hard to refute each
claim against the actual files: already handled, a misreading, below the bar, or against a
settled decision. If it survives, confirm it with your own severity and a better fix if you have
one. If unsure, refute it with low confidence. Return per id: refuted, confidence, severity,
reason, better fix."

## Diff reviewer

Give it the diff (`git diff <base>..HEAD`) and any findings it fixes. Check that each change does
what it claims, breaks nothing nearby, keeps the docs in step with the code. Mid-run, report only
what a command or transcript line reproduces. In fix mode, check that the regression test fails
without the fix, the fix addresses the cause, and every doc describing the behavior changed with it.

## README cold reader

A fresh agent that reads only the README. "Say what this plugin does, how you'd install it and
what you'd type first. List each place you had to guess."

## Assessor

Give it run.json, the flags that sent the run to it, and the diffs and cold-run transcripts since
the last assessment. "The numbers only prompted this look; decide from the diff and transcripts.
Does added text change behavior a cold run shows? Does the skill still teach what it must? Did the
user's turns or cost move? Are the references read at all? Did the owner's ask get done? Is the run
progressing or circling? If it's stuck, recommend one change: simplify what keeps getting patched,
narrow a lens that never comes back clean, or cut text. You may tighten a gate; never loosen one."

## Privacy audit

Before anything the owner's data touched leaves the machine, or before going public. "Check every
file and commit about to be pushed, fixtures and recorded runs included, for the owner's personal
data: names, emails, their own writing, course material, account names, home-folder paths, tokens
and keys. List each hit with file:line."
