# knowledge-base

A Claude Code plugin that turns a pile of material into a knowledge base that answers questions
with citations. It works for a research project, a course, a legal or policy corpus, competitive
intel, a personal archive, pretty much any body of sources you keep coming back to.

It's deliberately small. Everything is plain Markdown, a `CLAUDE.md` map, a JSON manifest that
tracks what's been captured, and seven Python scripts with no dependencies. No database, no
embeddings, no framework.

## Install

```
/plugin marketplace add gusmcgee/knowledge-base
/plugin install knowledge-base@knowledge-base
```

## Using it

You don't need to learn any commands. Just talk to Claude about the KB and the skill picks it up:

- "set up a KB for my thesis sources"
- "I already have 200 PDFs in this folder, organize them"
- "run an update" or "grab the new stuff"
- "how does the 2019 paper relate to the one we added last week?"
- "is the KB current?"
- "write the memo from what we have"

Answers come from the files with citations, not from memory. Every capture ends by updating the
indexes, and the audit fails the KB when an index is stale, a link is dead, or a file never got
triaged.

## What's in it

- `skills/knowledge-base/SKILL.md` is the skill itself.
- `skills/knowledge-base/references/` covers the architecture, the capture loop, connections,
  conventions, and how to draft output from the KB.
- `skills/knowledge-base/scripts/` has the scripts. `kb_init.py` scaffolds a new KB and copies the
  rest into its `tools/` folder, so a KB keeps working without the plugin installed. `kb_sync.py`
  brings those copies up to date when the plugin changes.
- `skills/knowledge-base/templates/` has starting points for every file type the KB uses.

## License

MIT
