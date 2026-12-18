# House style: the judgment calls

Read this when you write or review a plugin's scripts, SKILL.md or layout. The hard rules are in
`.claude/CLAUDE.md`. `check_house_style.py` checks the mechanical ones, with each plugin's known
exceptions in `house-style-exceptions.json` next to SKILL.md. Don't restate either in a plugin.

## Paths

In SKILL.md, use `${CLAUDE_SKILL_DIR}`, in double quotes:
`python3 "${CLAUDE_SKILL_DIR}/scripts/x.py"`. The variable is filled in only in SKILL.md, not in
references read with Read, so SKILL.md names the scripts folder once and references just name the
script.
gooder-writing still uses `${CLAUDE_PLUGIN_ROOT}`. Before converting it, check with the
`claude-code-guide` agent that `allowed-tools` patterns expand `${CLAUDE_SKILL_DIR}`.

Scripts copied into the person's own folder are exempt from the full-path rule. knowledge-base's
`tools/` copies run as `python3 tools/kb_audit.py`, since they have to keep working without the
plugin.

## Script output

A new script the model reads prints one JSON line on stdout that the model can parse, and errors to
stderr. Exit 0 for ok, 1 for a handled failure, 2 for bad usage. Plain text is fine for output a
person reads, and for scripts copied into the person's folder.

## Prose a skill writes for people

It leads with what the person needs, includes the details that matter and leaves out the rest. A
cold-run lens checks it.

## templates/ and assets/

`templates/` holds files to fill in. Name a rendered one `<target>.tmpl` with `{{UPPER_SNAKE}}`
placeholders. `assets/` holds files shipped as they are, under their real names.

## Where state goes

Never write under the plugin root. Updates replace it, so anything written there is lost. State
goes in the person's own folder or a configured directory, like gooder-writing's `profile_dir`
setting.

Keep personal preferences out of the skill. The owner's own habits belong in their own CLAUDE.md
or memory. A shipped skill holds only what any installer needs.

## Dependencies

Standard library by default, plus git and the `claude` CLI where needed. A plugin that needs more
(pymupdf, say) settles three things at its touchpoint 1: where its runtime venv lives, how tests
skip when the package is missing, and how pyright finds it.
