# Docs: README and diagrams

Read this when a plugin's README or diagrams change. knowledge-base's README and
`docs/explainer/` are the model to follow.

## README outline

Second person, plain, short sentences, no hype, prose wrapped at about 100 columns. A dev-only
plugin, like skill-workshop, may keep it short: what it does, Install and License.

1. `# <plugin-name>`, then a short intro that opens "A Claude Code plugin that ...".
2. `## Install`, near the top:

   ````
   ```text
   /plugin marketplace add gusmcgee/claude-plugins
   /plugin install <name>@gusmcgee
   ```
   ````

   Then "Then run `/reload-plugins`." and any setting the person may want to change.
3. `## First run`: what to say first and what happens.
4. How it works: one section per idea, each with its diagram. Explain the color legend once in
   prose, before the first diagram.
5. A "You say | What happens" table of example requests.
6. `## Ground rules`: bold-lead bullets for what it always or never does.
7. `## What's in here`: one bullet per folder that matters.
8. `## License`: "MIT. See [LICENSE](LICENSE)."

Cover the realistic paths. Odd cases belong in the skill, if anywhere.

## Diagrams

Each figure goes in the README like this, with the `<img>` tag on one line:

```
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/<name>-dark.png">
  <img alt="<the figure, step by step>" src="docs/img/<name>-light.png">
</picture>
```

The paragraph after a figure explains solid versus dashed lines and any example numbers in it.

Never edit the PNGs. They're built from two files:

- `docs/explainer/build.py` is an importable module with no side effects. It has a `Fig` class
  (`box`, `path`, `label`, `lines`, `svg`), a `STYLE` string with the light colors on `:root` and
  dark overrides on `:root[data-theme="dark"]`, an `ALT` dict, one function per figure, and
  `FIGS = [(name, fn), ...]`. Lane colors: you `#b88a00`, Claude `#3345b5`, a script `#0e7a6b`, a
  file `#7444b0`.
- `docs/explainer/render.py` imports `FIGS` and `STYLE`, builds a light and a dark page per figure
  on GitHub's page colors, and has headless Chrome screenshot each at twice the viewBox size into
  `docs/img/<name>-light.png` and `-dark.png`.

Rebuild with `python3 plugins/<name>/docs/explainer/render.py` (needs Google Chrome). Keep the
README alt text word for word the same as the figure's `ALT` entry, so the two never drift.

## Checking the rendered PNGs

Reviewers missed visual problems the owner caught, so look at every changed figure yourself after
rendering. Open both the light and the dark PNG with Read and check:

- no clipped or overlapping text, and nothing cut off at the edges
- every box readable in both themes, with enough contrast in dark mode
- arrows run the same order as the real sequence in the code, one step at a time
- dashed means "only sometimes", as the paragraph after the figure says
- even spacing between boxes and lanes, with no box crowding its neighbor

Fix problems in build.py, render again, and look again.
