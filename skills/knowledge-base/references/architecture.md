# Architecture — four layers

The folder names change per project; the **layers** don't. What makes this work isn't the
directory tree, it's that each layer has a different rule about who may edit it.

```
 sources/      L1  IMMUTABLE     originals, exactly as received + manifest + canonical URLs
 <content>/    L2  REGENERABLE   clean Markdown converted from L1 — usually one file per source doc
 connections/  L3  KB-NATIVE     reasoning built across L2 — the part that isn't in any source
 my-work/      L4  THE USER'S    outputs written using L1–L3; never mixed into them
 templates/    --  conventions   the document + connection templates this KB files to
 tools/        --  scripts       manifest.py, kb_audit.py, kb_index.py, check_links.py,
                                 kb_scan.py, kb_sync.py (refreshes the rest from the skill)
 CLAUDE.md     --  the map       always in context; everything else is opened on demand
```

## L1 — `sources/` (immutable)

Every original goes here byte-for-byte: PDFs, HTML snapshots, exports, transcripts. **Never edit
an original.** Two indexes live alongside:

- `manifest.json` — capture *status* per source id. Items change only through
  `tools/manifest.py` so the list stays sorted and well-formed; the config fields (`id_scheme`,
  `source_scheme`, `version_token`, `categories`, `audit`) are edited by hand. This is the ground truth for "do we have this yet."
- `SOURCES.md` — canonical *location* per captured file: the URL/DOI/path you'd re-fetch from,
  plus access caveats (auth required, login identity, paywall, expiry).

Splitting status from location matters. Status is a machine-checked set you diff against reality;
location is prose a human reads when something needs re-fetching. Folding them into one file gets
you a table nobody updates.

**The rule that makes re-fetching safe:** because L1 is never edited and L2 is fully derived from
it, re-converting a changed source is a non-event. Nothing of value lives in L2 that isn't
reproducible from L1 — the irreplaceable material is in L3.

## L2 — derived content (regenerable)

Usually one clean Markdown file per source document (a long source can split into several, all
claimed in the manifest), following a fixed template
(the KB's `templates/TEMPLATE-document.md`): YAML frontmatter → summary/key-points → terminology → body →
open questions → references. Subdivide by *kind* of material, not by topic:

| Project type | Typical L2 folders |
|---|---|
| Research project | `papers/`, `notes/`, `data/`, `background/` |
| Course | `units/`, `slides/`, `quizzes/`, `assignments/`, `syllabus/` |
| Policy/legal corpus | `statutes/`, `regulations/`, `cases/`, `filings/`, `memos/` |
| Competitive intel | `vendors/`, `analysts/`, `field/`, `measurements/` |

Topic-based folders rot, because topics get discovered *after* filing and every document belongs
to several. Kind-based folders are stable, and cross-topic threading is L3's job — that's the
whole reason L3 exists.

Keep numbered or dated filenames that mirror the source's own ordering (`01-introduction.md`,
`2024-03-smith-attention.md`). Kebab-case.

## L3 — `connections/` (KB-native)

One file per relationship between two places in the KB, plus `CONNECTIONS.md` as the index, plus
a compact **spine** of recurring threads inlined into `CLAUDE.md` so it's always in context.
Full spec in `connections.md`.

This is the layer that makes a KB reason instead of file. It's also the only layer you can't
regenerate — so it gets its own folder, never inline annotations in L2.

## L4 — `my-work/` (the user's own output)

Drafts, posts, papers, memos — anything the user is producing *using* the KB. Subfoldered by
type, with frontmatter recording date, prompt/brief, and which sources were used. Kept strictly
separate from L1–L3: it is not corpus material, and it must never end up cited as a source.

L4 is why the other three exist. How to write into it — voice, sourcing discipline, what never
to name in the output, when to save — is `using-the-kb.md`.

### KB-native files inside content folders

Some files live in an L2 folder but aren't derived from any source: a task playbook sitting next
to the material it serves (`quizzes/answering-playbook.md`), a hand-written digest. They're L3 in
substance. List them in `manifest.json`'s `audit.ignore` so the orphan check stays quiet — and
therefore stays meaningful.

## `CLAUDE.md` — the map

The only file always in context, so it holds exactly what must always be true:

1. **Standing mandate** — the KB's job, in 3 duties (answer with citations / keep current /
   record connections).
2. **How to work here** — grounding + citation rules, project-specific framing and vocabulary,
   answer-format preferences.
3. **Directory map** — one row per folder.
4. **Connections spine** — the recurring threads, one line each with links.
5. **Project facts** — dates, people, constants that answers depend on, each one cited.
6. **Index tables** — one row per captured document with a "covers…" summary, generated from the
   documents (`audit.indexes`; one table by default, several when the corpus has more than one
   natural axis). This is the retrieval index: it's how you know which file to open without
   grepping everything.
7. **Known gaps** — the nuanced ones; the flat list lives in the manifest.
8. **Verification log** — outcomes checked against reality, each with its cause.

It also carries working sections the template ships (what the user's asks mean, adding new
material, health). Keep it a map, not a copy. If a fact needs a paragraph, it belongs in an L2 doc
or a `connections/` note, linked from a one-line bullet here.

**When the corpus outgrows one map.** Past roughly a hundred documents the index table stops
paying for its context cost, and `kb_audit.py` warns (`map-size`) once the map passes about 40,000
characters. Split it: `CLAUDE.md` keeps one line per *folder* (what's in it and
how it's ordered, never a count that would go stale) and each content folder gets its own `INDEX.md` with the per-document
rows. The map's job is unchanged — tell you which file to open in one hop — it just does it in
two for a big corpus.

Do it through `audit.indexes`, one entry per file, and **leave `audit.map_file` pointed at the real
map**:

```json
"indexes": [
  {"file": "papers/INDEX.md",   "section": "Index", "dirs": ["papers"]},
  {"file": "statutes/INDEX.md", "section": "Index", "dirs": ["statutes"]}
]
```

`map_file` is not the index — it's the file the facts section, the verification log, the spine and
the sweep date are checked in. Re-pointing it at a folder's `INDEX.md` sends those checks to the wrong file:
the facts and verification-log checks find nothing there and pass, the sweep-date and spine
checks complain about sections an index never has, and `CLAUDE.md`'s own TODOs stop being
checked. A declared `INDEX.md`
lives inside a content folder, but the scripts know it's an index, not a document to capture.
Create each one with its `## Index` heading and table header before the first `--apply`, which
reads the map's old `## Index` (and any other map section with "Index" in its heading) too, so
a summary that lived only there carries over. Then
replace `CLAUDE.md`'s old `## Index` section, banner and rows, with a short hand-written
`## Folders` list, one line per folder pointing at its `INDEX.md`. Nothing generates or checks
that list, so keep it to what doesn't change: what each folder holds and how it's ordered.
