---
paths:
  - "plugins/gooder-writing/**"
---

# gooder-writing

One skill that writes in its installer's own voice and learns from their edits. v1 is built
(scripts, SKILL.md, references and skill evals); trigger tuning and the owner's own use are what's
left before release. Paths below are relative to `plugins/gooder-writing/`.

## Source of truth

- `DESIGN.md` is the spec everything gets built from. Read it before changing anything. Its
  "Working on this project" section says which calls to make yourself and which to bring to the
  owner.
- When a decision changes, update the section of `DESIGN.md` it belongs to in the same change.
- Any meaningful change to `DESIGN.md` goes through a review round before it counts as settled.
  A round is independent reviewers on design consistency, Claude Code platform claims (checked
  against current docs with the claude-code-guide agent), the person's experience and runtime cost,
  plus a build dry run. Merge duplicate findings, verify the survivors, then check the fixes the
  same way until a pass comes back clean. Typo-level edits are exempt. The `design-review`
  workflow (`.claude/workflows/design-review.js` at the repo root, args `{"round": N}`) runs one
  full round; keep its settled-decisions list current when a decision changes.
- Bring big-picture decisions (what the person sees, runtime cost, a settled decision) to the owner
  in plain words with a concrete example. Make low-level calls yourself.
- Don't start building v2 until the owner has agreed its implementation strategy and said go.

## Layout

- `README.md` is the reader-facing explanation. Keep it consistent with `DESIGN.md` whenever the
  design changes.
- `docs/contracts.md`: every script's commands and output and every shared file format. Builders
  work from it; change it in the same commit as the code.
- `docs/explainer/render.py` also writes `page.html`, an older explainer page that is no longer
  maintained.
- `tests/`: script tests, `tests/support/` (harness and a fake `claude`),
  `tests/fixtures/claude/` (recorded runs on made-up text; never record the owner's writing) and
  `tests/fixtures/corpus/` (a public-domain corpus for end-to-end runs).
- `.claude-plugin/plugin.json` holds the version and the `profile_dir` setting. The skill is
  `skills/gooder-writing/`: `SKILL.md`, `references/`, `scripts/` (`state.py`, `judge.sh`, the
  guards and the `gooder/` package), and `templates/`. Skill eval cases are in the plugin's
  `evals/`, in the `claude plugin eval` format. The full planned layout, v2 included, is under
  "Layout" in `DESIGN.md`.
- `NOTES.md` (owner notes, task stack, review notes) and `skills/gooder-writing-workspace/` (the
  skill-creator workspace) are private and gitignored. Never commit them.

## Commands

Run from the repo root.

- Tests: `python3 -m unittest discover -s plugins/gooder-writing/tests -t plugins/gooder-writing`
- Types: `pyright` (the root `pyrightconfig.json` covers this plugin).
- Diagrams: `python3 plugins/gooder-writing/docs/explainer/render.py`

## Rules that aren't obvious from the code

- Scripts may also call the `claude` CLI.
- Never write state under `${CLAUDE_PLUGIN_ROOT}`. Updates replace it. The profile lives in its
  own git repo at `~/.claude/gooder-writing/` by default.
- The existing non-keyboard characters to leave alone include the `≥`/`≤` in `DESIGN.md` and the
  `—`-style escapes in the `charset.json` example.
- `DESIGN.md` prose wraps at 100 columns. Table rows stay on one line, since a line break inside a
  row breaks the table.
