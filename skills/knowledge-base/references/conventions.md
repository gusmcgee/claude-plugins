# Conventions and anti-drift rules

## Naming

- Kebab-case everywhere: `04-cyberspace.md`, `2024-03-smith-attention.md`.
- Filenames mirror the source's own ordering scheme (unit numbers, dates, docket numbers). If the
  source has no ordering, use `YYYY-MM-author-topic`.
- Slugs are stable. Renaming a file breaks every connection pointing at it — if you must rename,
  point the manifest at the new path (`manifest.py status ID captured --file NEW`), re-run
  `kb_audit.py` and fix the fallout in the same commit. For a split-off doc, pass `--no-also --also`
  with the remaining `--also` paths and the new one instead, since `--file` names the main doc. If
  its summary lives only in an index row, copy it into the doc's `covers:` first. The change stamps
  a re-capture; once the links are fixed, `manifest.py reviewed ID` clears it, since the content
  didn't change.

## Frontmatter

Every derived document opens with YAML recording *provenance*: where it came from, which version,
who wrote it, what license. The point is being able to answer "is this still accurate?" without
re-fetching everything. See the KB's `templates/TEMPLATE-document.md`.

## The provenance contract

Two fields carry it, and both are **source-scheme-specific in spelling but universal in job**:

- **id** — what uniquely and stably identifies this source. Stable across renames and re-titling.
- **version** — the source's own token that *changes when the source changes*.

Record which spelling this KB uses in `manifest.json` (`source_scheme`, `version_token`) so every
capture uses the same one. The adapters:

| Scheme | id | version token |
|---|---|---|
| `drive` | `drive:/folder/file` | `modifiedTime` |
| `git` | `repo@path` | commit SHA touching that path |
| `http` | canonical URL | `ETag`, else `Last-Modified`, else body sha256 |
| `file` | path from the pile root, or the first 12 hex of its sha256 if names churn | `mtime`+size+sha256, as `kb_scan.py` writes it |
| `doi` | DOI | publisher version / preprint `vN` |
| `api` | record id | the API's own `updated_at` / revision field |

A KB that stores `version` gets staleness for free: `manifest.py diff` compares the enumerated
token against the stored one and reports captured docs whose source has moved. A KB that doesn't
has to *remember* to re-capture, which means it won't.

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
summaries over, replace it with a short pointer list, or `index-leftover` warns.

**Adopting this on an existing hand-written index is safe.** Its File cells must name the derived
docs' paths in the KB; a hand index kept beside a pile names pile paths, so rewrite those first
(`kb_index.py` refuses `--apply` rather than drop the notes on a row pointing at nothing). After
`--apply`, each kept summary is reported as `covers-in-table` until it's copied into its doc's
`covers:`. Only a table under a heading with "Index" in it (or a declared section) is adopted, so
rename the heading of a hand index called anything else first. Rows are read by their *header*, not
by column position, so `| Week | File | Notes |` is understood (a `Notes`, `Contents` or `Summary` column, or a header naming the summary like `What it
covers`, is recognised as the summary and preserved). A key column like `Week` is only kept if you declare it
(`"key": "week"`); the default index renumbers its `#` column, so an undeclared one blocks
`--apply` (`unread-column`) unless each value is already in that frontmatter field. A declared
key comes from frontmatter, falling back to the table's value with a `no-key` warning (not under
a `#` label, which reads as a row counter, so give a key a real name). Each declared section needs its `## <section>` heading and a
`| # | Title | Type | File | Covers |` header (the `key_label` in place of `#`) in place, and its
`INDEX.md` file created, before the first `--apply`; the audit reports a missing one. A row no file path can be read out of is reported as
`unparsed-row` and `--apply` is withheld rather than silently rewriting prose that exists nowhere
else.

Every index row needs a **"covers…" summary that is not the title restated**. The row's job is to
let you decide whether to open the file. `| 04 | Cyberspace | ... | Physical vs digital spaces;
"code is law"; attention economy; the Grand Bargain |` is a usable row. `| 04 | Cyberspace | ...
| About cyberspace |` is noise that costs context on every turn.

## Anti-drift rules

These are the failure modes that actually kill knowledge bases, in order of how often they do it:

1. **Prose gap lists drift, and they drift invisibly.** "Not yet captured" written as paragraphs
   is wrong within two updates, and the sentence reads exactly as true the day after it stops being
   true — so nothing catches it. The manifest is authoritative; `CLAUDE.md` keeps only the handful
   of gaps with nuance a flat list can't carry, plus a date. Each `known_upcoming` entry carries a
   `checked` date: a sweep either removes the entries it just resolved or re-affirms the rest
   (`manifest.py upcoming touch`), and `gap-stale` reports any entry not re-read since the last
   sweep. Semantics can't be checked, but "did anyone look?" can.
2. **Titles are not ids.** Sources rename things. Key everything on an id that doesn't change.
3. **Untriaged is invisible.** Every enumerated item ends as `captured` or `skip` — with a note on
   *why* it was skipped. An id in neither state is a gap nobody will ever see again. The same goes
   for *files*: if one source produced two derived docs, the manifest claims both (`--file` plus
   `--also`), or the second one is orphaned from the source it came from.
4. **Capture time-limited material while it's live.** Prompts, postings, and pages that expire are
   gone permanently once they rotate out. If something has a visible due date or expiry, capture it
   in the sweep where you first see it, not the next one.
5. **Stale indexes lie.** Updating the index is part of capturing, not a follow-up task — which
   is why it is generated from the documents rather than retyped: write `covers:` in the file,
   run `kb_index.py --apply`, and the row cannot disagree with what it describes. How many tables
   there are, and what they are keyed by, is the corpus's business; that every row comes from a
   document is not.
6. **Don't annotate regenerable files.** See `connections.md`.
7. **Record preferences the moment they're given.** A formatting or voice correction stated once
   goes into `CLAUDE.md` immediately. Never make the user repeat themselves.
8. **Date your sweeps.** `*Last full sweep: YYYY-MM-DD.*` at the bottom of the gaps section (a new
   scaffold says `none yet (scaffolded DATE)` until its first full sweep, and the audit ages that
   scaffold date the same way). A KB
   that can't say when it was last checked can't be trusted for what's missing.
9. **A miss without a cause teaches nothing.** The verification log's value is the *cause* column,
   not the anecdote — the cause is what transfers to the next miss and the next corpus, and it's
   the easiest part to skip. The starter taxonomy ships in the `CLAUDE.md` template.
10. **A connection can go stale without breaking.** `connections/` is the one layer that can't be
   regenerated, and re-capturing a changed source doesn't touch it — which is the point, but it
   also means a `contrasts` whose underlying distinction the source has since dropped keeps
   asserting itself with both links still resolving. `check_links.py` catches a dangling anchor, not
   a claim that quietly stopped being true. Dated like rule 1: `manifest.py status ID captured` with a new
   `--file` or `--version` on an already-captured item stamps `recaptured`, `connection-decay` then names every connection
   citing that doc, and `manifest.py reviewed ID` clears it once they have actually been re-read.
11. **The crib sheet needs citations most.** A map's facts section short-circuits retrieval — it
   gets read *instead of* the corpus — so a fact that quietly stops being true there is
   unfalsifiable without re-reading everything. Every bullet ends in a document + section, or
   says plainly that it is KB-native (a user decision, not a corpus claim), written in italic
   parentheses: *(KB-native: user decision)*.

12. **Copied tools rot.** Each KB owns copies of these scripts, which is what makes it portable and
   what makes it go stale. `python3 tools/kb_sync.py` reports the drift; `--apply` refreshes. Pass
   `--skill-dir` with the installed skill's folder unless the KB vendors the skill. Given no
   `--skill-dir`, it resolves the skill **vendored-first** — `<kb-root>/.claude/skills/knowledge-base/`, then
   `$KB_SKILL_DIR`, then `~/.claude/skills/knowledge-base/`, then the plugin install — so a cloned KB upgrades from the copy that travels with
   it rather than from an install the cloner doesn't have.
   **Never fix a KB's needs by editing its copy** — the next sync overwrites it. Put the change in
   the skill, or in `manifest.json` config where the script already reads one.

## Check them, don't just state them

Most of the twelve are machine-checkable, and these are the findings `tools/kb_audit.py` reports:

```bash
python3 tools/kb_audit.py              # errors -> exit 1
python3 tools/kb_audit.py --strict     # warnings fail too
```

| Finding | Rule it enforces |
|---|---|
| `index-stale` | a captured file that never made it into the map or a declared `INDEX.md` (#5) |
| `orphan-doc` | a derived doc no manifest item claims (#3) |
| `manifest-disk` | a captured item whose file is gone (#3) |
| `scaffold-todo` | a skeleton nobody finished (a `TODO` in backticks is prose, not a marker) |
| `sweep-date` | missing or older than `--max-age` days (#8) |
| `frontmatter` | a derived doc with no provenance |
| `connection-index` / `connection-form` | a connection nobody can find, or with one endpoint |
| `spine-missing` | a theme with 3+ connections and no spine line |
| `verify-cause` | a verification-log row with an outcome but no cause (#9) |
| `index-gen` | the Index and the documents disagree (#5, mechanically) |
| `facts-cite` | a fact in the map that names no source (#11) — any `## <Something> facts` heading |
| `gap-stale` | a known-upcoming entry not re-checked since the last sweep (#1) |
| `connection-decay` | a connection citing a doc re-captured since anyone read it (#10) |
| `unindexed-doc` / `double-indexed` | a derived doc no index covers, or two do (#5); printed under `index-gen` |
| `unparsed-row` | an existing index row `--apply` can't read, so it refuses to rewrite until you fix it (#5); printed under `index-gen` |
| `version-missing` | a captured item with no version token, which `diff` can never see change (the provenance contract) |
| `map-size` | a map past ~40,000 characters, paid for on every turn (#5) |
| `index-leftover` | an undeclared map section with "Index" in its heading whose table still names docs, such as the old `## Index` after a split into `INDEX.md` files or into other map sections; replace it with a short pointer list (#5) |
| `moved-row` | a row filed under a section whose `dirs` don't cover it; `--apply` moves it, summary included; printed under `index-gen` (#5) |
| `dead-summary` | a row pointing at no file whose summary no document's `covers:` holds (often a hand index naming pile paths); `--apply` refuses until its File cell names the doc; printed under `index-gen` (#5) |
| `covers-in-table` | a summary that lives only in an index row (an adopted table) — copy it into the doc's `covers:`; printed under `index-gen` (#5) |
| `interleaved-text` / `duplicate-row` | prose between an index section's table rows, or two rows for one doc with different summaries; `--apply` refuses rather than delete either; printed under `index-gen` (#5) |
| `ignored-row` | a row for a file listed in `audit.ignore`; `--apply` drops it; printed under `index-gen` (#5) |
| `missing-section` | an index section (declared, or the default `## Index`) whose heading or table doesn't exist yet; printed under `index-gen` (#5) |
| `unread-column` | a hand-written row holding text `--apply` would drop: a summary in a column kb_index doesn't read, a real key column that isn't declared (unless the value is already in that frontmatter field), or a row no section's `dirs` cover; `--apply` refuses until it's moved (#5) |
| `links` | dead links and anchors, such as a rename's fallout (see Naming) |

Run it at the end of every sweep, and before telling the user the KB is current. Configure it per
project through `manifest.json`'s `audit` object: `content_dirs` (left out, every top-level folder
except the layer folders counts, so a folder you add later is picked up; if a KB lists them, add the
new folder to the list), `ignore` (KB-native files living
inside a content folder), `map_file`, `indexes`, `max_age` (days before a sweep or gap entry is
stale, default 30), and `skip_dirs` (folder *names* the link check skips, matched anywhere in the
path; originals in `sources/` are skipped already, since their links can't be fixed).

## What earns a folder

A folder when the material has a **different lifecycle or edit rule** — sources are immutable,
derived regenerates, connections are hand-built, user work is output. Not when it's merely a
different topic; that's what the connection graph and index summaries are for. Three documents
that would share a folder can just share a filename prefix.

## Answer discipline

The conventions exist to serve answers. When answering from the KB:

- Search, open, and **verify** before citing. If you answered from memory first, say so and check.
- Cite document + section, precisely enough to navigate to.
- Consult `CONNECTIONS.md` when a question touches a spine theme — that's what it's for.
- Distinguish corpus knowledge from outside knowledge, out loud, every time.
- Say "the KB doesn't cover this" plainly when true. Then offer to capture it.

Full treatment — retrieval order, drafting in the user's voice, task playbooks, and writing
verified outcomes back into the KB — is in `using-the-kb.md`.
