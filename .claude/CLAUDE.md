# claude-plugins

This repo is a Claude Code plugin marketplace (`gusmcgee`) kept as a monorepo. The marketplace
manifest is `.claude-plugin/marketplace.json`, and each plugin lives in its own folder under
`plugins/`. Every plugin folder is self-contained: its own `.claude-plugin/plugin.json`, README,
license, tests and docs, with nothing reaching outside it. One `pyrightconfig.json` at the root
type-checks every plugin: run `pyright` from the root.

The plugins target Claude Code only. Claude Code-specific features (like `argument-hint` in
SKILL.md) are fine, and portability to claude.ai, the API or other agents is not a goal.

## Skills

`.claude/settings.json` turns on the plugins for developing this repo, but it doesn't install them.
Install each one once per clone, but skip `skill-creator` if you have claude.ai's copy, so you
don't end up with two:

```
claude plugin install pyright-lsp@claude-plugins-official --scope project
claude plugin install skill-creator@claude-plugins-official --scope project
claude plugin install plugin-dev@claude-plugins-official --scope project
claude plugin marketplace add ./ --scope local
claude plugin install skill-workshop@gusmcgee --scope project
```

They're for developing this repo only. A shipped skill must stay self-contained: never make it
call, mention or depend on any of them, or on any other skill.

| Skill or agent | Use it for |
|---|---|
| `skill-workshop` (this repo's own plugin) | Any work on a plugin here: the house style, adding a plugin, the docs pipeline and the dev loop (new, improve, fix). It brings in `skill-creator`. |
| `skill-creator` | Creating or editing a skill, its description and its evals. Use claude.ai's `anthropic-skills:skill-creator` if you have it, else the `skill-creator` plugin. Either way, write evals in the format below. |
| `plugin-dev` | Claude Code reference for the plugin pieces skill-workshop doesn't teach: hooks, MCP servers, agents, slash commands and plugin settings. Skip its `skill-development` skill and `skill-reviewer` agent (skill-creator and skill-workshop's review lenses cover those), its `create-plugin` command and `plugin-structure` skill (skill-workshop's new-plugin steps and house style win), and its `plugin-validator` agent (run the validate commands below instead). |
| `pyright-lsp` | Type errors as you edit. Needs `pyright-langserver`, which comes with `pyright` (`brew install pyright` or `npm install -g pyright`). |
| `claude-code-guide` agent (built in) | Checking any claim about how Claude Code works against the current docs before building on it. |
| `workflow-authoring` (built in when dynamic workflows are on) | Editing `.claude/workflows/design-review.js`. |
| `gooder-writing` (the owner's install of this repo's plugin) | Anything written as the owner: commit messages, READMEs, release notes. |

Skill evals go in the plugin's `evals/` folder in the `claude plugin eval` format, one folder per
case. The `skill-creator` plugin's copy still says `evals/evals.json`; don't use that.

## Rules for every plugin

- Scripts use only the Python 3 standard library, plus git. Python 3.9 is the oldest they support,
  so run the tests with `/usr/bin/python3` (the 3.9 that macOS ships) as well as `python3`.
- Keyboard characters only in docs and code: no em dashes, curly quotes or arrows. Leave the
  existing ones alone, including any a script parses or writes (like the arrow `manifest.py`
  matches in fact citations).
- Before changing a plugin's `plugin.json` (including `userConfig`), hooks or the marketplace
  manifest, check the change against the current docs with the claude-code-guide agent.
- Both plugins set `version` in `.claude-plugin/plugin.json`, so installs keep their cached copy
  until it changes. Bump it in any commit that changes what an installed plugin does
  (knowledge-base also keeps it in its SKILL.md's `metadata.version`).
- Validate before every release, from the repo root:
  `claude plugin validate --strict .claude-plugin/marketplace.json`,
  `claude plugin validate --strict plugins/<name>` and
  `claude plugin validate --strict plugins/<name>/skills` (the skill's components).
- Each plugin's diagrams live in `docs/explainer/build.py`, and `docs/explainer/render.py`
  rebuilds the PNGs in `docs/img/` from it (needs Google Chrome). Change the diagrams there, never
  by editing the PNGs.
- Skill evals: `claude plugin eval plugins/<name>` (each case runs real model calls).
- Run a plugin in place: `claude --plugin-dir plugins/<name>`.

## knowledge-base

The skill lives in `plugins/knowledge-base/skills/knowledge-base/`.

- Tests: `python3 -m unittest discover -s plugins/knowledge-base/tests -t plugins/knowledge-base`
- Diagrams: `python3 plugins/knowledge-base/docs/explainer/render.py`

## gooder-writing

One skill that writes in its installer's own voice and learns from their edits. v1 is built
(scripts, SKILL.md, references and skill evals); trigger tuning and the owner's own use are what's
left before release. Paths below are relative to `plugins/gooder-writing/`.

### Source of truth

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

### Layout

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

### Commands

Run from the repo root.

- Tests: `python3 -m unittest discover -s plugins/gooder-writing/tests -t plugins/gooder-writing`
- Types: `pyright` (the root `pyrightconfig.json` covers this plugin).
- Diagrams: `python3 plugins/gooder-writing/docs/explainer/render.py`

### Rules that aren't obvious from the code

- Scripts may also call the `claude` CLI.
- Never write state under `${CLAUDE_PLUGIN_ROOT}`. Updates replace it. The profile lives in its
  own git repo at `~/.claude/gooder-writing/` by default.
- The existing non-keyboard characters to leave alone include the `≥`/`≤` in `DESIGN.md` and the
  `—`-style escapes in the `charset.json` example.
- `DESIGN.md` prose wraps at 100 columns. Table rows stay on one line, since a line break inside a
  row breaks the table.
