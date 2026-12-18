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

Its working rules are in `.claude/rules/gooder-writing.md`, which loads once Claude reads or
edits a file under `plugins/gooder-writing/`.
