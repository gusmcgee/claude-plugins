# Conventions and anti-drift rules

## Naming

- Kebab-case everywhere: `04-water-rights.md`, `2024-03-smith-canopy.md`.
- Filenames mirror the source's own ordering scheme (unit numbers, dates, docket numbers). If the
  source has no ordering, use `YYYY-MM-author-topic`.
- Slugs are stable. Renaming a file breaks every connection pointing at it — if you must rename,
  point the manifest at the new path (`manifest.py status ID captured --file NEW`), re-run
  `kb_audit.py` and fix the fallout in the same commit. For a split-off doc, re-pass its `--also`
  list with the new path (`--no-also --also ...`) instead. The change stamps a re-capture; once the
  links are fixed, `manifest.py reviewed ID` clears it.

## Frontmatter

Every derived document opens with YAML recording *provenance*: where it came from, which version,
who wrote it, what license. The point is being able to answer "is this still accurate?" without
re-fetching everything. See the KB's `templates/TEMPLATE-document.md`.

## The provenance contract

Every source has a stable **id** and a **version** token that changes when the source changes;
`manifest.json` records which spelling this KB uses (`source_scheme`, `version_token`). The
per-scheme table is in SKILL.md's *Provenance and staleness*.

## Index tables

**Nothing in an index may be a fact that exists only in the index.** That is the rule; generation
is how it is kept. `tools/kb_index.py --apply` builds the rows from each document's frontmatter —
`title:` (or `short_title:` when the real name is too long to scan), `type:`, the path, and
`covers:` — so a summary is written once, in the document, and cannot drift from what it describes.
Never hand-edit a row: edit the document, then regenerate. `kb_audit.py` fails on a row pointing at
nothing or a document with no row, and warns when a row's title, type or summary disagrees with its
file.

**One table is the default, not the rule.** A corpus whose documents come in different shapes —
readings numbered by unit, decks and quizzes keyed by week, filings by docket — is honestly indexed
by several tables with different key columns, and flattening them into one loses the axis the
material actually has. Declare them in `manifest.json`:

```json
"audit": {
  "map_file": "CLAUDE.md",
  "indexes": [
    {"section": "Unit Index",     "dirs": ["units"],   "key": "unit", "key_label": "Unit"},
    {"section": "Lecture Slides", "dirs": ["slides"],  "key": "week", "key_label": "Week"},
    {"file": "papers/INDEX.md", "section": "Index", "dirs": ["papers"]}
  ]
}
```

`key` is any frontmatter field, so a `Week` column is generated rather than retyped — which is the
test of whether a column belongs in an index at all. If an axis isn't in the documents, put it
there; don't keep it only in the table. Every derived doc must land in exactly one index, and
`unindexed-doc` / `double-indexed` report it when the `dirs` don't add up. Once sections are declared,
the template's single `## Index` is no longer generated: after the first `--apply` carries its
summaries over, replace it with a short pointer list.

**Adopting this on an existing hand-written index is safe.** Rows are read by their *header*, not
by column position, so `| Week | File | Notes |` is understood (a `Notes`, `Contents` or `Summary`
column, or a header like `What it covers`, is recognised as the summary and preserved). Only a
table under a heading with "Index" in it (or a declared section) is adopted, and its File cells
must name the derived docs' paths in the KB, not pile paths. A key column like `Week` is kept only
if you declare it (`"key": "week"`); the key then comes from frontmatter, falling back to the
table's value with a `no-key` warning. Each declared section needs its `## <section>` heading, a
`| # | Title | Type | File | Covers |` header (the `key_label` in place of `#`) and its `INDEX.md`
file in place before the first `--apply`. Wherever a row holds text `--apply` would drop, it
refuses and names the row rather than silently rewriting prose that exists nowhere else. After
`--apply`, each kept summary is reported as `covers-in-table` until it's copied into its doc's
`covers:`.

Every index row needs a **"covers…" summary that is not the title restated**. The row's job is to
let you decide whether to open the file. `| 04 | Water Rights | ... | Riparian vs prior
appropriation; "first in time, first in right"; the 1987 basin settlement |` is a usable row. `| 04 | Water Rights | ...
| About water rights |` is noise that costs context on every turn.

## Anti-drift rules

These are the failure modes that actually kill knowledge bases, in order of how often they do it:

1. **Prose gap lists drift, and they drift invisibly.** The manifest is authoritative; `CLAUDE.md`
   keeps only the gaps with nuance a flat list can't carry, plus a date. Each `known_upcoming`
   entry carries a `checked` date: a sweep removes what it resolved and re-affirms the rest
   (`manifest.py upcoming touch`), and `gap-stale` reports any entry not re-read since the last
   sweep.
2. **Titles are not ids.** Sources rename things. Key everything on an id that doesn't change.
3. **Untriaged is invisible.** Every enumerated item ends as `captured` or `skip` — with a note on
   *why* it was skipped — or stays pending on purpose with a reason and a Known gaps line. An id in neither state is a gap nobody will ever see again. The same goes
   for *files*: if one source produced two derived docs, the manifest claims both (`--file` plus
   `--also`), or the second one is orphaned from the source it came from.
4. **Capture time-limited material while it's live** (see Time-limited material in
   `capture-loop.md`).
5. **Stale indexes lie.** Updating the index is part of capturing: write `covers:` in the file and
   run `kb_index.py --apply` (see Index tables above).
6. **Don't annotate regenerable files.** See `connections.md`.
7. **Record preferences the moment they're given.** A formatting or voice correction stated once
   goes into `CLAUDE.md` immediately. Never make the user repeat themselves.
8. **Date your sweeps.** `*Last full sweep: YYYY-MM-DD.*` at the bottom of the gaps section (a new
   scaffold says `none yet (scaffolded DATE)` until its first full sweep). A KB
   that can't say when it was last checked can't be trusted for what's missing.
9. **A miss without a cause teaches nothing.** The verification log's value is the *cause* column,
   not the anecdote — the cause is what transfers to the next miss and the next corpus, and it's
   the easiest part to skip. The starter taxonomy ships in the `CLAUDE.md` template.
10. **A connection can go stale without breaking.** Links that still resolve don't prove the
   claim holds. Re-capturing a doc stamps `recaptured`, `connection-decay` names every connection
   citing it, and `manifest.py reviewed ID` clears it once they've been re-read (see Decay in
   `connections.md`).
11. **The crib sheet needs citations most.** A map's facts section short-circuits retrieval — it
   gets read *instead of* the corpus — so a fact that quietly stops being true there is
   unfalsifiable without re-reading everything. Every bullet ends in a document + section, or
   says plainly that it is KB-native (a user decision, not a corpus claim), written in italic
   parentheses: *(KB-native: user decision)*.

12. **Copied tools rot.** `python3 tools/kb_sync.py` reports drift and `--apply` refreshes (see
   SKILL.md's kb_sync rows for `--skill-dir` and resolution order). **Never fix a KB's needs by editing
   its copy**; put the change in the skill, or in `manifest.json` config.

## Check them, don't just state them

Most of the twelve are machine-checkable, and these are the findings `tools/kb_audit.py` reports:

```bash
python3 tools/kb_audit.py              # errors -> exit 1
python3 tools/kb_audit.py --strict     # warnings fail too
```

| Finding | Rule it enforces |
|---|---|
| `index-stale` | a captured file missing from its index (#5) |
| `orphan-doc` | a derived doc no manifest item claims (#3) |
| `provenance` / `sources-row` | a doc whose `id:`, `version:`, `source:` or `withdrawn:` frontmatter disagrees with the manifest or disk, or that has no `sources/SOURCES.md` row naming its source id |
| `manifest-disk` | a captured item whose file is gone (#3) |
| `scaffold-todo` | a skeleton nobody finished (a `TODO` in backticks is prose, not a marker) |
| `sweep-date` | missing or older than `--max-age` days (#8) |
| `frontmatter` | a derived doc with no provenance |
| `connection-index` / `connection-form` | a connection nobody can find, or with one endpoint |
| `spine-missing` | a theme with 3+ connections and no spine line |
| `verify-cause` | a verification-log row with an outcome but no cause (#9) |
| `index-gen` | the Index and the documents disagree (#5, mechanically); kinds marked `gen` print under it |
| `facts-cite` | a fact in the map that names no source (#11) — any `## <Something> facts` heading |
| `gap-stale` | a known-upcoming entry not re-checked since the last sweep (#1) |
| `connection-decay` | a connection, a doc in an `audit.native` folder, or a map fact citing a doc re-captured since anyone read it (#10) |
| `unindexed-doc` / `double-indexed` | a derived doc no index covers, or two do (#5, `gen`) |
| `unparsed-row` | an index row `--apply` can't read, so it refuses until fixed (#5, `gen`) |
| `version-missing` | a captured item with no version token, so `diff` can't see it change |
| `map-size` | a map past ~40,000 characters, paid for on every turn (#5) |
| `index-leftover` | an undeclared map section with "Index" in its heading still listing docs, e.g. the old `## Index` after a split; replace it with a pointer list (#5) |
| `moved-row` | a row under a section whose `dirs` don't cover it; `--apply` moves it (#5, `gen`) |
| `dead-summary` | a row pointing at no file, with a summary no `covers:` holds; `--apply` refuses until its File cell names the doc (#5, `gen`) |
| `covers-in-table` | a summary only in an index row; copy it into the doc's `covers:` (#5, `gen`) |
| `interleaved-text` / `duplicate-row` | prose between table rows, or two rows for one doc; `--apply` refuses (#5, `gen`) |
| `ignored-row` | a row for a file in `audit.ignore`; `--apply` drops it (#5, `gen`) |
| `missing-section` | an index section whose heading or table doesn't exist yet (#5, `gen`) |
| `unread-column` | row text `--apply` would drop (an unread summary column, an undeclared key column, a row no `dirs` cover); `--apply` refuses (#5, `gen`) |
| `links` | dead links and anchors, e.g. after a rename (see Naming) |

Run it at the end of every sweep, and before telling the user the KB is current. Configure it per
project through `manifest.json`'s `audit` object: `content_dirs` (default: every top-level folder
except the layer folders; if a KB lists them, add new folders to the list), `ignore` (KB-native files living
inside a content folder), `native` (folders of docs the KB writes itself, like research notes or
memos: indexed, but needing no manifest item), `map_file`, `indexes`, `max_age` (days before a sweep or gap entry is
stale, default 30), and `skip_dirs` (folder names the link check skips anywhere in the path;
`sources/` is skipped already).

## What earns a folder

A folder when the material has a **different lifecycle or edit rule** — sources are immutable,
derived regenerates, connections are hand-built, user work is output. Not when it's merely a
different topic; that's what the connection graph and index summaries are for. Three documents
that would share a folder can just share a filename prefix.

## Answer discipline

The conventions exist to serve answers; how to answer from the KB (retrieval order, citing,
drafting in the user's voice, writing verified outcomes back) is in `using-the-kb.md`.
