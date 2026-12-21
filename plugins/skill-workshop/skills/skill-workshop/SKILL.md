---
name: skill-workshop
description: How to work on the skill plugins in this monorepo (the gusmcgee marketplace) - the house style, adding a plugin to the marketplace, the README and diagram pipeline, the checks to run, and which existing tools to use for skills, evals, hooks and review. Use for any work on a plugin here, even a small one - fixing a plugin's script, improving a skill, converting a plugin to house style, adding a new plugin, its README, diagrams, evals or marketplace entry. Not for skills or code outside this repo's plugins/.
license: MIT
---

# skill-workshop

What's particular to this repo when you change one of its plugins. The hard rules are in
`.claude/CLAUDE.md`; this adds the judgment calls and points to the tools that already do the rest.

## How to work

- **Know what the plugin is for before changing it.** Read its SKILL.md, README and DESIGN.md if it
  has one. Judge every change by whether it helps that purpose.
- **Make the smallest change that does it.** Prefer deleting or rewording to adding. Before adding a
  rule because something went wrong once, ask whether a capable model with the goal in view would
  handle it anyway; if so, sharpen the goal instead. Skills here are frameworks that different
  models use in different situations, so state goals, essentials and hard limits, and leave the
  details to the model.
- **Check it really works** on one realistic case, not only the tests that prompted the change.
  Fresh cases catch a fix that only fits the case that found it.
- **The owner judges what matters.** Show them the outputs that depend on taste or judgment before
  iterating on them, and ask early about anything hard to reverse. Test scores and reviewers can't
  tell a real problem from noise as well as they can.
- **Spend tokens where a check can change the outcome.** One reviewer over many, rerun only what a
  change touches, and stop when the plugin does its job, not when reviewers run out of things to say.

## Use the existing tools

| For | Use |
|---|---|
| Writing or editing a skill, its description and evals | `skill-creator` |
| Hooks, MCP servers, agents, commands, plugin settings | `plugin-dev` |
| Cold runs of a plugin in a clean sandbox | `claude plugin eval plugins/<name>` (CLAUDE.md has the case format) |
| Reviewing or cleaning up code | `/code-review`, `/simplify` |
| Claims about how Claude Code works | the `claude-code-guide` agent |

## This repo's specifics

- `python3 "${CLAUDE_SKILL_DIR}/scripts/check_house_style.py" plugins/<name>` checks the mechanical
  house-style rules; known deviations are listed in `house-style-exceptions.json`.
- Read a reference when its topic comes up:
  - `references/house-style.md`: the judgment calls in scripts, SKILL.md and layout.
  - `references/new-plugin.md`: adding a plugin to the repo and marketplace.
  - `references/docs.md`: the README outline and the diagram pipeline.
- Before pushing anything the owner's data touched, check it for their private details: the repo
  is public.
