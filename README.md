# Claude Plugins

My plugins for Claude Code, and the `gusmcgee` marketplace that serves them.

## Structure

- **`/plugins`** - One folder per plugin. Each one is self-contained, with its own manifest, README
  and license.

## Installation

Add the marketplace once, then install whichever plugin you want:

```
/plugin marketplace add gusmcgee/claude-plugins
/plugin install knowledge-base@gusmcgee
```

You can also browse for them in `/plugin`.

## Plugins

- [knowledge-base](plugins/knowledge-base) - Build and maintain a durable, indexed, cited knowledge
  base for any body of material.
- [gooder-writing](plugins/gooder-writing) - Drafts and edits in your own voice, checks each draft
  with a blind judge, and learns from what you send.
- [skill-workshop](plugins/skill-workshop) - How to work on this marketplace's skill plugins: the
  house style, adding a plugin, the docs pipeline and which existing tools to use.

## License

MIT. See [LICENSE](LICENSE).
