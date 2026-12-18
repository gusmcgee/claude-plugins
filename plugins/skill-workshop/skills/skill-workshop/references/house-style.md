# House style: the judgment calls

Read this when you write or review a plugin's scripts, SKILL.md or layout. The hard rules are in
`.claude/CLAUDE.md`. The mechanical ones are checked by
`python3 "${CLAUDE_SKILL_DIR}/scripts/check_house_style.py"`, with each plugin's known exceptions
in `house-style-exceptions.json` next to SKILL.md. Don't restate those here or in a plugin. This
file covers what a script can't check.

## Paths in SKILL.md and references

Use `${CLAUDE_SKILL_DIR}`, in double quotes: `python3 "${CLAUDE_SKILL_DIR}/scripts/x.py"`. It's
shorter than `${CLAUDE_PLUGIN_ROOT}/skills/<name>/` and doesn't hard-code the skill's folder, and
the quotes survive spaces in install paths. gooder-writing still uses `${CLAUDE_PLUGIN_ROOT}`.
Before converting it, check with the `claude-code-guide` agent that `allowed-tools` patterns expand
`${CLAUDE_SKILL_DIR}`.

Scripts copied into the person's own folder are exempt from the full-path rule. knowledge-base's
`tools/` copies run as `python3 tools/kb_audit.py`, since they have to keep working without the
plugin.

## Script output

A new script the model reads prints one JSON line on stdout: `{"ok": true, ...}`, or
`{"ok": false, "error": {"code": ..., "message": ...}}`. Exit 0 for ok, 1 for a handled failure,
2 for bad usage. The model parses one line reliably, while free text invites it to guess. Plain
text is fine for output a person reads, and for scripts copied into the person's folder.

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

## Spec documents

A plugin with several scripts or its own state keeps a `DESIGN.md` (what it does and why, settled
decisions, layout) and a `docs/contracts.md` (every command's input and output and every shared
file format). Builders work from contracts.md, and it changes in the same commit as the code. A
single-script plugin doesn't need either.

## Versions

Bump `version` in plugin.json in any commit that changes what an installed plugin does.
knowledge-base also bumps `metadata.version` in its SKILL.md, until it's converted.
