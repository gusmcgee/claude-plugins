# The capture loop

The procedure for getting new material into the KB. Runs in full on an explicit trigger ("run an update",
"sync", "grab this week"). When the user hands over a single file or link, run Steps 3–8 for that
item only: put it where the source's enumeration would find it, take its id and version token the
way Step 1 would, and leave the sweep date alone (if Step 8's audit says the sweep is overdue, tell
the user and offer one). Each project's `UPDATE-PLAYBOOK.md` is this loop with Steps 1–4 made concrete for that
project's actual sources — keep it updated as you learn the terrain.

---

## 1. Enumerate what exists at the source

Get a complete list of candidate items with **stable ids**. Never a partial list: enumerate the
whole corpus every sweep, because sources don't release in order and a "next item" assumption
silently skips things.

Write the enumeration to a scratch file as JSON — `[{"id": ..., "name": ..., "type": ...,
"version": ...}, ...]` — so Step 2 is mechanical and you never re-derive it from tool output.

**Carry the version token.** Whatever this source uses to say "this item changed" — a Drive
`modifiedTime`, a commit SHA, an `ETag`, `mtime`+hash, a publisher version — enumerate it as
`version`. It costs nothing at this step and it is the only thing that makes *staleness*
detectable later; without it, re-capture is something a human has to remember. The KB's
`manifest.json` records which token it is in `source_scheme` / `version_token`.

**If the corpus is already on disk**, that enumeration is a command rather than a scrape:

```bash
python3 tools/kb_scan.py ~/path/to/pile --out /tmp/scan.json --id path   # or --id hash
```

It emits exactly the shape Step 2 wants and flags byte-identical duplicates filed under different
names. Decide `path` vs `hash` ids once, record it in `id_scheme`, and never mix the two — the
manifest can't tell them apart, and half the corpus quietly stops being diffable.

Practical notes worth recording in the project playbook once discovered:
- Per-call output limits that truncate long JSON (stash to a variable, pull in slices).
- Auth/identity requirements, and the fact that a session may silently need re-login.
- Any id-attribution quirks (duplicated ids, garbled entries near unreleased items) — re-query
  that section rather than trusting a suspicious id.

## 2. Diff against the manifest

```bash
python3 tools/manifest.py diff /path/to/scrape.json                # new + changed
python3 tools/manifest.py diff /path/to/scrape.json --mark-stale   # record the re-capture queue
python3 tools/manifest.py import /path/to/scrape.json              # park it all as pending
```

`diff` prints every id not yet in `manifest.json` — that's the work list. **Do not eyeball this
against prose**; hand-diffing drifts the moment the corpus outgrows a screenful.

It also prints every **captured** id whose `version` has moved since capture: a document you
already hold that no longer matches its source. Those are as real a gap as an uncaptured item and
far easier to miss, because the KB looks complete. `--mark-stale` writes the queue into the
manifest so `pending` lists it, and `status ID captured --version NEW` clears it on re-capture.

A capture date is not a freshness guarantee and neither is a document's own due date — only the
version token answers "has this changed?"

Then `import` it. Every new id lands as `pending` in one command, so an item you run out of time
for is a *recorded* gap rather than an invisible one. Triage from there.

## 3. Resolve each new item to its actual content

Source listings usually point at a wrapper (a redirect, a landing page, a record) rather than the
document. Resolve to the real artifact, then fetch it. Standing rules:

- **Always capture the hard ones** (slide decks, auth-gated PDFs, attachments) rather than leaving
  them for manual download later — "later" never comes and they become permanent gaps.
- Don't pipe binary through tool output; download to disk and read from there.
- Note per-format extraction gotchas in the playbook as you hit them.

## 4. Extract the text

Long documents exceed extraction limits. The general fix is chunked extraction with an explicit
offset, tracking total length so you know when you're done — not guessing a slice size.

Real piles are uneven. The calls the scripts can't make for you:
- **Encoding:** check it (`file -I`) before reading; old piles hold cp1252, Mac Roman and UTF-16
  text, which `iconv` converts.
- **Email** (.eml, mbox): use a real MIME parser so quoted-printable, base64 and encoded subjects
  come out right. An attachment worth keeping is its own derived doc (`--also`); so is each member
  of a .zip worth keeping.
- **HTML and wiki exports:** keep the main content, drop nav, banners, footers and scripts, and
  turn `[[wikilinks]]` and embeds into ordinary Markdown links.
- **OCR'd or garbled text:** repair it and list each repair in the doc, so a reader can check it
  against the original. Math extracts silently wrong even from born-digital PDFs (exponents and
  sums flattened, a not-equals turned into equals), so check formulas against the rendered page
  (`pdftoppm`). Read a scanned or handwritten page the same way when OCR fails; skip it, with a
  Known gaps line, only if nothing is legible.
- **Data, code and notebooks:** capture what they document or conclude (schema, quirks, stated
  findings), not their rows, and re-check a notebook's saved outputs against the data before
  citing them.
- **A source with its own frontmatter:** keep the KB's fields and rename its clashing keys
  (`wiki_type:`).
- **One feed of dated entries** on the web: one id per entry, versioned by the entry's own date.
  A local mbox or chat export stays one id per file, and its doc covers the entries. Resolve
  user ids to names once, in one doc the others link to.

## 5. Convert and file

- Original → `sources/`, untouched. For a pile on disk, mirror its relative path under `sources/`
  with `cp -p`; later sweeps still enumerate the pile, not `sources/`. A re-capture's new original
  replaces the old one.
- Clean Markdown → the right L2 folder, following the KB's `templates/TEMPLATE-document.md`. Kebab-case, numbering
  mirroring the source's own scheme. On a re-capture, replace the Body and re-check the sections you
  wrote (Summary, Key Points, `covers:`, misread fixes) against the new text rather than starting
  them over.
- Add a row to `sources/SOURCES.md` for each derived doc: file, type, id, canonical URL, access
  caveats.
- Mark it in the manifest:
  ```bash
  python3 tools/manifest.py status ID captured --file path/to/file.md --version TOKEN
  # one source, several derived docs? name the rest: --also path/to/other.md
  # brand-new id also needs: --name "..." --type ... --category ...
  # not real content (admin cruft, submission mechanisms, live feeds):
  python3 tools/manifest.py status ID skip --name "..." --type ... --category admin --notes "why"   # or whichever of the KB's categories fits
  ```

Triage every id from Step 2 to `captured` or `skip`. A pending id left over is a recorded gap, and
Step 6 doesn't date the sweep until there are none.

**One source can yield several derived docs** — a long page split by topic, an appendix broken
out. The manifest must claim all of them (`--file` plus `--also`), or the unclaimed ones become
orphans that no sweep will ever re-check against their source. If a re-capture drops one,
re-pass the rest with `--no-also --also ...`. The reverse works too: several ids can claim one
doc (each day of a chat channel), with the doc's `id:`/`version:` naming one and its Summary the
rest.

## 6. Update the indexes — ALWAYS

This is the step that gets skipped under time pressure, and skipping it is what kills KBs.

- Write the document's `covers:` frontmatter — a real one-line summary, not the title restated —
  then `python3 tools/kb_index.py --apply` to regenerate the index tables. The row is
  generated from the file, so the summary is written once, in the file, and cannot drift from it.
- Refresh `CLAUDE.md`'s **known gaps** section (headline items only; the manifest holds the full
  list). Bump its *Last full sweep* date only after a full sweep (enumerate, diff, and triage every id), never for a
  single added item.
- **Reconcile both gap lists against what this sweep just captured** — the map's section *and* the
  manifest's `known_upcoming`. This is the part of Step 6 that gets skipped most, because a gap entry reads as true forever: a sweep once captured four items its own gap
  list went on telling the next sweep to go find, with the audit clean throughout. Remove what you
  resolved (`manifest.py upcoming remove --match "..."`) and re-affirm the rest
  (`manifest.py upcoming touch`); `gap-stale` reports entries nobody re-read.
- Update **project facts** if a date, name, or constant changed — with a citation, since that
  section is read *instead of* the corpus.
- Update `UPDATE-PLAYBOOK.md` itself if the source's structure or URL patterns changed.

`kb_audit.py` in Step 8 fails on a captured file that never made it into an index, and warns on an
index row that disagrees with the document it points at (`--strict` fails on that too), which is
what makes this step enforceable rather than aspirational.

## 7. Connection sweep

Read the new material against what's already captured and record every real relationship
(see `connections.md`). Do it now, in the same pass — connections spotted during capture are the
ones you'll never re-spot later.

**If this sweep re-captured a changed source, re-read the connections that cite it.** Links that
still resolve are not evidence the claim still holds: a `contrasts` built on a distinction the
source has since dropped goes on asserting itself, and nothing mechanical catches it because
nothing is broken. Re-capturing an already-captured id (a new `--file` or `--version`) stamps it, so `kb_audit.py` reports
`connection-decay` for every connection citing that doc until `manifest.py reviewed ID` says they
were re-read. Find them with `grep -l` over `connections/` for the doc's filename *and* the short
name the prose uses for it, and update each one's "why it matters" row in `CONNECTIONS.md` if the
claim changed. Check the map's Project facts citing the doc too.

## 8. Verify and report

```bash
python3 tools/kb_index.py --apply            # regenerate the index tables from the documents
python3 tools/kb_audit.py --strict           # the whole checklist: index, orphans, frontmatter,
                                             # links, sweep date, gap freshness, connections
python3 tools/manifest.py pending           # what this sweep left untriaged or stale
```

If `kb_index.py` refuses `--apply` (a row holds text it would drop, or a section is missing), fix
or create what it names first; `--force` would drop that text.

Fix what the audit finds **now**, in this sweep. Warnings you carry forward are how a KB ends up
untrustworthy one small thing at a time.

Then report to the user, concretely: what was new, what got converted, what connections were
added, what needs a manual step, and what's still outstanding (`manifest.py pending`,
`manifest.py stats`).

---

## Removed sources

`manifest.py diff` lists every tracked id missing from a fresh enumeration. Check each at the
source before acting:

- **Renamed or moved, under path ids:** one missing id plus one new one. Record the new id as
  captured with the same `--file` (and any `--also` docs), the new `--version` and its
  `--name`/`--type`/`--category`, then mark the old one
  `status OLD skip --no-also --notes "renamed to NEW"`. Update the derived doc's `id:`, `source:`
  and `version:` frontmatter and its `sources/SOURCES.md` row, and move the original in `sources/`
  to the new path rather than keeping two copies.
- **Renamed or moved, under `hash` ids:** `diff` lists it as MOVED when the item has a stored
  path (`import` or `--path` records one), and otherwise shows nothing. Either way, update the doc's `source:`, its `SOURCES.md` row and the original's
  path in `sources/` by hand, then pass `--path NEW` so the next diff stops listing it.
- **Edited, under `hash` ids:** also one missing id plus one new one, but the content changed.
  Re-convert the doc (new `id:`, `version:` and `SOURCES.md` Source id), record the new id as
  captured as above, mark the old one `status OLD skip --notes "replaced by NEW"`, and re-read the
  connections citing the doc yourself, since nothing stamps a brand-new id.
- **Withdrawn, repealed, retracted or deleted** (a retraction still listed shows up as version
  drift instead; treat it the same): keep it `captured` and run
  `manifest.py status ID captured --withdrawn YYYY-MM-DD --notes "why"`, which stops `diff` from
  listing it again. Keep the original in `sources/`, add `withdrawn: YYYY-MM-DD` to the derived
  doc's frontmatter with one line saying so at the top of its summary, start its `covers:` with
  "Withdrawn:", add a line to the map's **Known gaps**, and re-read every connection that cites
  it. `--withdrawn` stamps it like a re-capture, so `connection-decay` holds you to that until
  `manifest.py reviewed ID`.
- **Gone before it was ever captured** (a `pending` id): `manifest.py status ID skip --notes "gone
  before capture"`.

## Re-checking for *changed* sources

Live sources (web pages, shared docs, wikis) update in place. Periodically — or when something
looks off — re-fetch a known source and compare against the stored conversion. Because
connections live outside L2, re-converting is safe. If it changed, record the new token with
`manifest.py status ID captured --version NEW`, which stamps the Step 7 connection re-read, then
`manifest.py reviewed ID` once that's done; `kb_audit.py` flags any anchor a renamed heading broke.

## Time-limited material

Anything with a visible expiry — a prompt that rotates out, a posting, a page that resets each
cycle — gets captured in the sweep where you **first see it**, not the next one. Material that
disappears is gone permanently, and a gap you can never close is worse than one you can. If an
item is announced but has no id yet, record it with `manifest.py upcoming add "..."` so the next
sweep goes looking for it — and the sweep that finds it is the one that removes the entry.
