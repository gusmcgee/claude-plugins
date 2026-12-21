# skill-workshop

A Claude Code plugin with what's particular to this repo when Claude works on one of its plugins:
how to approach a change, the house style, the steps for adding a plugin to the marketplace, and
the README and diagram pipeline. For the rest it points to tools that already exist: skill-creator
for skills and evals, plugin-dev for hooks and other plugin parts, `claude plugin eval` for cold
runs, and `/code-review` and `/simplify` for code.

It's built for working on this monorepo, not as a general plugin.

## Install

From the repo root, once per clone:

```text
claude plugin marketplace add ./ --scope local
claude plugin install skill-workshop@gusmcgee --scope project
```

It loads from the working copy, so edits take effect at the next session or after
`/reload-plugins`.

## What's in here

- `skills/skill-workshop/SKILL.md` is the skill: how to work on a plugin here and which tool to
  use for what.
- `skills/skill-workshop/references/` holds the house style's judgment calls, the steps for adding
  a plugin and the docs pipeline.
- `skills/skill-workshop/scripts/check_house_style.py` checks the mechanical house-style rules.
- `evals/` has a cold-run case for a small fix.

## License

MIT. See [LICENSE](LICENSE).
