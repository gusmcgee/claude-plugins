# claude-plugins

This repo is a Claude Code plugin marketplace (`gusmcgee`) kept as a monorepo. The marketplace
manifest is `.claude-plugin/marketplace.json`, and each plugin lives in its own folder under
`plugins/`. Every plugin folder is self-contained: its own `.claude-plugin/plugin.json`, README,
license, tests and docs, with nothing reaching outside it.

The plugins target Claude Code only. Claude Code-specific features (like `argument-hint` in
SKILL.md) are fine, and portability to claude.ai, the API or other agents is not a goal.

## knowledge-base

The skill lives in `plugins/knowledge-base/skills/knowledge-base/`.

- Tests: `python3 -m unittest discover plugins/knowledge-base/tests`
- Diagrams: `python3 plugins/knowledge-base/docs/explainer/render.py` (needs Google Chrome). It
  rewrites the PNGs in `plugins/knowledge-base/docs/img/`.

## Skills

The plugins in `.claude/settings.json` are for developing this repo only. A shipped skill must
stay self-contained: never make it call, mention or depend on any of them, or on any other skill.

- Edit skills with `anthropic-skills:skill-creator`.
- `pyright-lsp` needs the `pyright` binary (`npm install -g pyright`).
