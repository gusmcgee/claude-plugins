# gooder-writing

A Claude Code plugin that ships one skill: it writes in its installer's own voice and learns from
their edits. v1 is built (scripts, SKILL.md, references and skill evals), packaged and tested end to
end on the owner's writing and as an installed plugin; trigger tuning and the owner's own use are
what's left before release.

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
  workflow (`.claude/workflows/design-review.js`, args `{"round": N}`) runs one full round; keep its
  settled-decisions list current when a decision changes.
- Bring big-picture decisions (what the person sees, runtime cost, a settled decision) to the owner
  in plain words with a concrete example. Make low-level calls yourself.
- Don't start building v2 until the owner has agreed its implementation strategy and said go.

## Layout today

- `DESIGN.md`, `README.md`, `docs/img/` (README diagrams, light and dark).
- `docs/contracts.md`: every script's commands and output and every shared file format. Builders
  work from it; change it in the same commit as the code.
- `tests/`: script tests, `tests/support/` (harness and a fake `claude`),
  `tests/fixtures/claude/` (recorded runs on made-up text; never record the owner's writing) and
  `tests/fixtures/corpus/` (a public-domain corpus for end-to-end runs).
- `README.md` is the reader-facing explanation. Keep it consistent with `DESIGN.md` whenever the
  design changes.
- `docs/explainer/`: `build.py` holds the diagrams and `render.py` rebuilds the README images from
  it. Change the diagrams there, never by editing the PNGs. `render.py` also writes `page.html`, an
  older explainer page that is no longer maintained.
- `NOTES.md` is private and gitignored (owner notes, task stack, review notes). Never commit it.
- The repo root is both the marketplace and the plugin: `.claude-plugin/marketplace.json` lists
  it with source `./`, and `.claude-plugin/plugin.json` holds the version and the `profile_dir`
  setting. The skill is `skills/gooder-writing/`: `SKILL.md`, `references/`, `scripts/`
  (`state.py`, `judge.sh`, the guards and the `gooder/` package), `templates/` and `evals/` (skill
  eval cases in the `claude plugin eval` format). The full planned layout, v2 included, is under
  "Layout" in `DESIGN.md`.
- `skills/gooder-writing-workspace/` is the gitignored skill-creator workspace (eval iterations,
  findings, experiment profiles). Never commit it.
- `.claude/` is for working on this repo only: this file, `settings.json`, which turns on the
  development plugins, and `workflows/design-review.js`, one DESIGN.md review round. Keep
  CLAUDE.md here, not at the root, where the plugin validator flags it.

## Commands

- `python3 docs/explainer/render.py`: rebuild the explainer page and README images (needs Chrome).
- `claude plugin validate --strict .`, `... .claude-plugin/plugin.json` and `... skills`: check the
  marketplace, the plugin manifest and the skill before every release.
- `claude plugin eval --eval-dir skills/gooder-writing/evals .`: run the skill eval cases (each
  case runs real model calls).
- `claude --plugin-dir .`: run the plugin in place while developing.
- `python3 -m unittest discover -s tests -t .`: run the script tests (also with
  `/usr/bin/python3`, the 3.9 that macOS ships, which is the oldest Python the scripts support).
- `pyright`: type-check the scripts and tests (config in `pyrightconfig.json`).

## Development tools

These are for building only. `.claude/settings.json` turns on the plugins; skill-creator comes from
the owner's own setup. The shipped plugin never depends on another skill or plugin.

- `anthropic-skills:skill-creator` for `SKILL.md`, the references and the skill evals.
- `plugin-dev` for the manifest, marketplace entry, `userConfig` and hooks. Skip its
  `skill-development` skill so skill-creator stays the one guide for the skill.
- pyright (through the `pyright-lsp` plugin) to type-check the Python scripts. It needs the
  `pyright` binary (`brew install pyright` or `npm install -g pyright`).
- `claude-md-management` to audit this file against the repo.

## Rules that aren't obvious from the code

- Scripts use only the Python 3 standard library, plus git and the `claude` CLI.
- Never write state under `${CLAUDE_PLUGIN_ROOT}`. Updates replace it. The profile lives in its
  own git repo at `~/.claude/gooder-writing/` by default.
- Keyboard characters only in docs and code: no em dashes, curly quotes or arrows. Leave the
  existing ones alone (the `≥`/`≤` in `DESIGN.md`, the `—`-style escapes in the
  `charset.json` example).
- `DESIGN.md` prose wraps at 100 columns. Table rows stay on one line, since a line break inside a
  row breaks the table.
- Prose written as the owner (README, release notes) goes through the gus-writing skill.
