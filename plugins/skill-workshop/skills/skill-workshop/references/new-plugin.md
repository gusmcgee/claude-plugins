# Adding a plugin

Read this when you add a plugin to the repo and its marketplace. Do it in new mode's `implement`
step, after touchpoint 1 approved the design. Paths are from the repo root.

## The folder

```
plugins/<name>/
  .claude-plugin/plugin.json
  LICENSE                      copy of plugins/knowledge-base/LICENSE
  README.md                    outline in docs.md
  DESIGN.md                    for plugins with several scripts or state
  docs/contracts.md            same
  docs/explainer/              build.py and render.py, if it has diagrams
  skills/<name>/
    SKILL.md
    references/                each file opens with "Read this when ..."
    scripts/
    templates/                 files to fill in, if any
  tests/__init__.py            empty, so tests import as the tests package
  evals/<case>/                at least one case
```

One skill per plugin, in a folder named like the plugin.

## Manifests

**plugin.json** keys, in this order: `name`, `version` (start at "0.1.0"), `description`,
`author` (`{"name": "Gus McGee"}`), `homepage`
(`https://github.com/gusmcgee/claude-plugins/tree/main/plugins/<name>`), `repository`
(`https://github.com/gusmcgee/claude-plugins`), `license` ("MIT"), `keywords`.

**One description** goes in plugin.json, the marketplace entry and the root README's plugin list,
word for word. Write it once, as one sentence ending in a period.

**Marketplace entry** in `.claude-plugin/marketplace.json`, appended to `plugins`, with keys in
this order: `name`, `description`, `author`, `source` (`./plugins/<name>`), `category`,
`homepage`. Entries carry no version; it lives in plugin.json.

**Root README:** one line in the Plugins list,
`- [<name>](plugins/<name>) - <description>`, with wrapped lines indented two spaces.

**SKILL.md frontmatter:** `name`, `description`, `license: MIT`. Load skill-creator to write the
description and body.

Check any change to plugin.json, hooks or the marketplace manifest against the current docs with
the `claude-code-guide` agent first, as CLAUDE.md requires.

## Repo files

- **pyrightconfig.json:** add `plugins/<name>` to `include`, the whole folder. Add an
  `executionEnvironments` entry only if its scripts import each other through a path set at
  runtime.
- **.gitignore:** `plugins/*/skills/*-workspace/` already covers skill-creator's workspace. Add
  the plugin's own private files, like owner notes or spikes.
- **.claude/CLAUDE.md:** a short section for the plugin with its test and diagram commands, and
  rules that aren't obvious from the code. Add only what was discussed with the owner. This is a
  protected path, so ask for the edit at touchpoint 1.

## Evals

Each case is a folder in `evals/` in the `claude plugin eval` format. A case without fixtures is
`prompt.md` (frontmatter with `max_turns`, `timeout_seconds` and `allowed_tools`, then the prompt
as a person would type it) plus `graders/<name>.md`, one statement each under `type: llm`,
`focus: trace`. prompt.md rejects `context`, so a case with fixtures is one `case.yaml`:
`schema_version: "1.0"`, `name`, `context.scaffold_script` (a script in the case folder that
builds the workspace), an `execution` block holding the prompt and those settings, and `graders`,
each with `name`, `type: llm`, `focus: trace` and `criteria`.

## Check it

```
check_house_style.py plugins/<name>
claude plugin validate --strict .claude-plugin/marketplace.json
claude plugin validate --strict plugins/<name>
claude plugin validate --strict plugins/<name>/skills
```

Then run it in place with `claude --plugin-dir plugins/<name>`, and check that a fresh session
lists the skill.
