# knowledge-base plugin

This repo is a Claude Code plugin and its own marketplace. The skill lives in
`skills/knowledge-base/`; the manifests are in `.claude-plugin/`.

It targets Claude Code only. Claude Code-specific features (like `argument-hint` in SKILL.md)
are fine, and portability to claude.ai, the API or other agents is not a goal.

## Skills

The plugins in `.claude/settings.json` are for developing this repo only. The shipped skill must
stay self-contained: never make it call, mention or depend on any of them, or on any other skill.

- Edit the skill with `anthropic-skills:skill-creator`.
- `pyright-lsp` needs the `pyright` binary (`npm install -g pyright`).
