# The connection graph

A filed document is inert. A KB earns its keep when it remembers that *this* claim in document A
is the same thread as *that* passage in document D, and that they disagree. That memory exists
nowhere in the sources — you have to build it and store it, or you re-derive it every session and
lose it every session.

## The rule that makes it durable

**Connections live only in KB-native files** — `connections/*.md`, `CONNECTIONS.md`, `CLAUDE.md`.
Never inside derived L2 documents.

Two reasons. Re-converting a changed source would wipe inline annotations, taking the one layer
you can't regenerate with it. And annotations inside derived files create false diffs that make it
impossible to see what actually changed at the source.

## Three tiers of retrieval

Sized so the useful thing is in context and the rest is one hop away:

1. **Spine** (in `CLAUDE.md`, always loaded) — the handful of recurring threads, one line each,
   linking to their connection files. This is what lets you *notice* a cross-document thread while
   answering, without reading anything.
2. **Index** (`connections/CONNECTIONS.md`, opened when a question touches a spine thread) — a table of every connection:
   name, type, endpoints, and a one-line "why it matters."
3. **Connection files** (opened when specifically relevant) — the actual explanation.

## File format

`connections/<slug>.md`:

```markdown
---
type: relates | builds-on | contrasts | contradicts | example-of
strength: core | supporting | minor
themes: [short-theme-slug]
---

# One-sentence claim as the title — what the relationship actually is

**[Doc A → Section](../folder/doc-a.md#section-anchor)** ↔ **[Doc B → Section](../folder/doc-b.md#section-anchor)**

One to three sentences: what's shared, what differs, and why it matters when answering. Link
sibling connections inline by relative path.
```

Conventions:
- Relative Markdown links with `#anchor` to **both endpoints, at section granularity**. Not
  wiki-links, not bare filenames — anchors are what make the link checkable and the citation
  precise.
- Connector glyph signals the type at a glance: `↔` relates, `→` builds-on/example-of, `✗` contrasts,
  `≠` contradicts.
- Title states the *claim*, not the topic. "Two different sets of four — don't conflate them"
  beats "Fours."
- After editing, run `python3 tools/kb_audit.py`. It runs the link check and also catches a
  connection missing from `CONNECTIONS.md` or a theme owed a spine line.

## Type semantics

| Type | Use when |
|---|---|
| `relates` | Same idea appears in both places, differently framed. |
| `builds-on` | B extends, refines, or operationalizes A. Directional. |
| `contrasts` | Similar-looking, genuinely different. These are the highest-value entries — they're where mistakes get made. |
| `contradicts` | The sources actually disagree. Say which you'd trust and why, or flag it unresolved. |
| `example-of` | B is a concrete instance of A's abstraction. Directional. |

## When to record

**The moment you spot it**, mid-task, without being asked. A connection noticed while answering a
question and not written down is gone. Recording costs three lines:

1. Create/append `connections/<slug>.md`.
2. Add a row to `connections/CONNECTIONS.md`.
3. If three or more connections now share a theme, add or extend its spine line in `CLAUDE.md`.

Never leave step 2 or 3 for later.

## What counts

Record: a term defined in one place and used loaded in another; a claim one source supports and
another undercuts; an abstraction and its worked example; two near-identical taxonomies that
aren't the same (label these `contrasts` and mark them as traps); a method described generally
and applied specifically.

Skip: two documents merely sharing a topic; anything a reader would infer from the index table;
restatements of the same sentence. A graph where everything connects to everything says nothing.

## Decay

Connections are the only layer that can't be regenerated, and re-converting a changed source
deliberately leaves them alone. The cost of that safety: a connection's **claim** can stop being
true while both of its links keep resolving perfectly. A `contrasts` built on a distinction the
source has since dropped goes on asserting itself, and nothing is broken, so nothing complains.

So re-capture carries an obligation. `manifest.py status ID captured --version NEW` (or a new `--file`) on an
already-captured item stamps `recaptured`; `kb_audit.py` then reports `connection-decay` for every connection citing that
document until `manifest.py reviewed ID` records that they were re-read. Re-reading means checking
the *claim*, not the links — whether the thing the connection says about those two passages is
still what they say. If it isn't, fix it or delete it; a graph nobody trusts is worse than a
smaller one.

## Themes and the spine

`themes:` slugs cluster connections into threads. When three or more connections share a theme,
it has earned a spine line in `CLAUDE.md`:

```markdown
- **Theme name** — the one-sentence claim the thread makes — [conn-a](connections/conn-a.md), [conn-b](connections/conn-b.md)
```

The spine is the KB's working memory. Keep it to the threads that actually recur; a spine listing
everything is just the index again, and it costs context on every single turn.
