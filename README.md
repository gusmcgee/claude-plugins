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

## License

MIT. See [LICENSE](LICENSE).
