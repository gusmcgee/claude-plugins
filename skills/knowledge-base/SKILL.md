---
name: knowledge-base
description: Build and maintain a durable, indexed, cited knowledge base for any body of material (research project, course, legal/policy corpus, competitive intel, personal archive). Use when the user wants to organize/index/sort a pile of sources, set up a KB or second brain, keep an existing KB current ("run a resource update", "sync", "grab the new stuff"), add captured material, record connections between ideas, draft output grounded in the corpus, or audit a KB for stale indexes and broken links.
license: MIT
argument-hint: "[init <dir> | update | add <source> | connect | audit | draft]"
metadata:
  version: "1.7.0"
---

# Knowledge Base

A pattern for turning a scattered body of material into a KB that **answers questions with
citations** instead of just filing documents. It is deliberately small: plain Markdown, a
`CLAUDE.md` map, a JSON capture manifest, and seven small Python scripts. No database, no embeddings,
no framework.

Six ideas carry the whole thing:

1. **Layers, not folders.** Immutable originals → derived clean docs → KB-native reasoning →
   the user's own output. Each layer has different edit rules. See
   `${CLAUDE_SKILL_DIR}/references/architecture.md`.
2. **A manifest is the source of truth for what's captured** — never prose in a README, which
   drifts silently. `scripts/manifest.py`.
3. **Connections are first-class files**, not annotations inside documents — so re-capturing a
   source never destroys the reasoning built on it. `${CLAUDE_SKILL_DIR}/references/connections.md`.
4. **Every capture ends by updating the indexes.** Non-negotiable; a KB with a stale index is
   worse than no KB, because it lies. `${CLAUDE_SKILL_DIR}/references/capture-loop.md`.
5. **Nothing in an index may be a fact that exists only in the index.** Title, type and path
   already live in the documents; the "covers…" summary belongs in the document's frontmatter, not
   in a table across the repo from it. `scripts/kb_index.py` builds the rows from the files and the
   audit flags it when the two disagree — a hand-kept index is correct the day it's written and quietly
   wrong after the next half-finished capture. *How many* tables there are and what they're keyed by
   is the corpus's business: declare them in `audit.indexes` (`references/conventions.md` has the
   format; `references/architecture.md` walks through a per-folder `INDEX.md` split), key a column on any frontmatter field
   (`week`, `unit`, `docket`), and if an axis isn't in the documents, put it there rather than
   keeping it only in the table.
6. **Check the rules mechanically.** Every anti-drift rule worth stating is worth enforcing:
   `tools/kb_audit.py --strict` fails the KB on a stale index, an untracked doc, a dead link,
   or an overdue sweep. A rule nobody checks stops being true.

## Choosing what to do

**The user speaks plain English; you operate the KB.** They should never have to learn a command,
remember a flag, or know that `manifest.json` exists. "What's left?", "do we have anything on
X?", "add this", "is it current?" — each of those is a complete instruction, and the mechanics
behind it are your problem, not theirs. Translate, run, report what you found.

The table maps how people actually phrase things. Match on intent, not wording — these are
examples, not a command list.

| User says | Do this |
|---|---|
| "set up a KB for X" with nothing captured yet | **Init** (below) |
| "organize this pile", "I already have 200 PDFs" | **Init**, then **Adopt** (below) — scan the pile into the manifest before converting anything |
| "run an update", "sync", "grab the new stuff" | Follow the project's `UPDATE-PLAYBOOK.md`; if absent, `${CLAUDE_SKILL_DIR}/references/capture-loop.md` |
| "add this paper/doc/file", or drops a single source | The playbook's Steps 3–8 for that item (`capture-loop.md` if there's no playbook). You already have it, so skip the full enumeration and diff. Put the original where the source's enumeration would find it (inside the pile, for a `file` scheme) so its id follows the KB's `id_scheme`, take its id and version token the way Step 1 would for that one item (for files, its record from a `kb_scan.py` run over the pile), and leave the sweep date alone |
| "how does X relate to Y", or you notice a link while working | `${CLAUDE_SKILL_DIR}/references/connections.md` — record it *immediately*, don't wait to be asked |
| "is the KB current?", "audit this" | `python3 tools/kb_audit.py --strict` (plain runs pass on warnings), then `manifest.py pending`. Report drift and **fix what you can in the same pass** |
| "write the post/memo/draft" | `${CLAUDE_SKILL_DIR}/references/using-the-kb.md` — the output layer: voice, sourcing rules, where it gets saved |
| Any substantive question about the material | Answer **from the files, with citations** — search, read, verify. Never from memory. If it touches a spine thread in `CLAUDE.md`, open `connections/CONNECTIONS.md` before answering. |
| Gives a correction or states a preference | Write it into the project's `CLAUDE.md` as a followable rule **in the same turn**, then continue |
| "what's left?", "how far along are we?", "what am I missing?" | `manifest.py stats` + `pending`; answer in prose — counts, what's blocked, what matters most — not a dump of the table |
| "do we have anything on X?", "did I already capture this?" | Search the content layers and `manifest.py diff`/`show`. Answer yes-with-citation, or no-and-offer-to-capture |
| "where did this come from?", "is this still accurate?" | The doc's frontmatter + `sources/SOURCES.md` row: original, canonical URL, capture date, access caveats |
| "clean this up", "tidy the KB", "fix whatever's broken" | `kb_audit.py --strict`, then **fix the findings**, then re-run to prove it. Report what changed |
| "that's wrong", "that's not what it says" | Open the file and check before conceding or defending. If the KB is wrong, fix the doc; if a conflation caused it, record a `contrasts` connection |
| "this source is outdated / superseded" | Re-capture if you can reach it; if it's been withdrawn, follow *Removed sources* in `capture-loop.md` (`--withdrawn`, a `withdrawn:` line in each derived doc, a connection re-read) |
| Working in a KB built a while ago | `python3 tools/kb_sync.py` if the KB vendors the skill at `.claude/skills/knowledge-base/`, else `python3 tools/kb_sync.py --skill-dir ${CLAUDE_SKILL_DIR}` so it compares against this skill, not some older install it finds first. Its copied tools drift from the skill silently; it reports the drift, and `--apply` refreshes them before you trust them |

## You run these, not the user

Every command in this skill is yours to execute. Run it, read the output, act on it, and report
what it said. **Never hand the user a block of shell commands to run themselves** — a KB whose
upkeep depends on its owner remembering a CLI is a KB that rots, which is the exact failure this
whole design exists to prevent. Show a command only when the user asks how something works, or
when it genuinely needs credentials, a browser session, or a download only they can perform.

Run them **without being asked**, at these moments:

| When | Run |
|---|---|
| You're about to say the KB is current, complete, or clean | `kb_audit.py --strict` and `manifest.py pending` (a stale queue shows only there) — verify it, don't claim it |
| Finishing any capture, however small | `kb_audit.py --strict`, and fix what it reports in the same pass (an overdue `sweep-date` on a single-item capture is reported to the user with an offer to sweep, not fixed) |
| After editing connections, indexes, or renaming a file | `kb_audit.py` (folds in the link check) |
| First substantive turn in a KB you haven't touched this session | `kb_audit.py --quiet`, and `kb_sync.py` (see *Working in a KB built a while ago* above for `--skill-dir`) if it's been a while |
| The user mentions material you haven't captured (without handing it over) | `manifest.py diff` / `import` — record it as pending before anything else (`manifest.py upcoming add "..."` if it has no id yet); when they hand it over, capture it (the playbook's Steps 3–8), and run a full sweep only when they ask for one |
| Asked "what's left?" / "how far along are we?" | `manifest.py stats` and `pending` |

If a run fails or reports problems, say so plainly with the output. Reporting a clean audit you
didn't run is the one thing that makes the whole KB untrustworthy.

## Init

Before choosing a layout, ask the user only what you genuinely can't infer: what the material is,
how it arrives, and what they'll *do* with the KB (write papers? answer questions? study?). That
last answer determines what the derived layer looks like — optimize the KB for the output.

Scaffold, then immediately fill in the project-specific parts — an empty scaffold is not a
deliverable.

```bash
python3 ${CLAUDE_SKILL_DIR}/scripts/kb_init.py <target-dir> \
  --name "Human-readable project name" \
  --layout research
```

`--layout` is one of research, course, corpus, project, legal, intel, archive or custom. Optional
flags: `--claim-types "What the vendor claims=vendors/;What we measured=measurements/"`,
`--source-scheme drive|git|http|file|doi|api`, `--categories`, and `--folders notes,papers,data
--group-label phase` (meant for custom; with a preset layout it replaces the preset's folders and
claim types). `--force` scaffolds into a folder that already has a `CLAUDE.md`, keeping a `.bak` of
anything it replaces; it refuses a KB whose manifest already has items or upcoming entries.

Three things are **elicited, not assumed** — they are what makes a KB about this material rather
than the last one. Each has a per-layout preset, so the defaults are sane and the questions are
only worth asking when the preset is wrong:

- **`--layout`** — the content folders. `sources/`, `connections/`, `my-work/`, `templates/` and
  `tools/` are universal and always created; everything else is domain-shaped. `project` presumes
  a sponsor and an incumbent to improve on; `legal` splits authority from argument; `archive` has
  no client at all.
- **`--claim-types`** — the kinds of claim this corpus mixes, generated into `CLAUDE.md` as its
  own rule. A sponsored build mixes *what the client asked for* with *what a standard requires*
  and *what the team decided*; a legal corpus mixes statute with case with internal memo; intel
  mixes vendor claim with our own measurement. Conflating any two is the failure this rule exists
  to catch — so where the layout has a preset (`project`, `legal`, `intel` and others; not
  `archive`, or any layout once `--folders` replaces its folders) the rule ships with the buckets
  filled and the ordering, ✅/❌ pair, and folder-is-a-hint caveat left as TODOs for you to write;
  otherwise it ships as a TODO asking whether the corpus mixes kinds of claim. Pass `none` for a
  corpus with one kind of claim.
- **`--source-scheme`** — what an id and a **version token** look like here. See *Provenance and
  staleness* below.

This writes the layer folders, `CLAUDE.md`, `UPDATE-PLAYBOOK.md`, `sources/manifest.json`,
`sources/SOURCES.md`, `connections/CONNECTIONS.md`, `templates/`, `my-work/README.md`, a
`.gitignore`, and copies the six maintenance
scripts into `tools/` (they live *in* the KB so it stays self-contained and portable).

After scaffolding, you must:
- Fill every `TODO` in `CLAUDE.md` (the citation example, the project framing, **Project facts**)
  and check the generated **Directory map** against this project. Leave no markers.
- Fill `UPDATE-PLAYBOOK.md`'s **Prerequisites** and **Steps 1–4** with how *this* material actually arrives
  (a website to scrape, a Zotero folder, an inbox, a shared drive, an API). This is the part
  that makes the KB self-driving later; a vague playbook means every future update is improvised.
- Check the **id scheme and version token** the layout guessed (`manifest.json`'s `id_scheme`,
  `source_scheme`, `version_token`) against the real source. IDs must be stable; titles are not.
- Write rule 4's claim taxonomy out properly (or answer its TODO, if the layout had no preset) — the labels are generated, the *ordering* (what
  outranks what, what each kind cannot settle) is the part that makes it usable and it is
  project-specific.
- Fill `sources/SOURCES.md`'s **Access notes** (auth, accounts, rate limits, expiry).
- Run `python3 tools/kb_audit.py --strict`. TODOs are warnings, so only `--strict` fails on them.
  Finish until it's clean. (Until the first full sweep, `sweep-date` ages from the
  scaffold date, so a new KB passes; it warns once that's older than `max_age` days.)

## Adopt an existing pile

Most KBs don't start empty — they start as a folder someone has been dumping into for two years.
Scaffold first (beside the pile, not inside it, with `--source-scheme file` since most layouts
default to a web or DOI scheme), then enumerate what's already there instead of converting files one
at a time and losing count:

```bash
python3 tools/kb_scan.py ~/path/to/pile --out /tmp/scan.json --id path   # or --id hash
python3 tools/manifest.py import /tmp/scan.json --category CATEGORY      # park it all as pending
python3 tools/manifest.py stats                                          # the size of the job
```

For a source that isn't a folder of files (DOIs, URLs, an API), skip `kb_scan.py` and write the
same JSON list yourself, as `capture-loop.md` Step 1 describes, then `import` it.
`CATEGORY` is one of `manifest.json`'s `categories`; `import` doesn't check it, so pick from the
list. `kb_scan.py` keeps only document-like extensions by default and prints how many it left out by
extension (dotfiles and the KB's own bookkeeping files are skipped quietly);
re-run with `--all` if any of those are sources (`--ext` replaces the default list rather than
adding to it).

Now the whole corpus is *recorded* before any of it is converted, so the work is a shrinking
pending list rather than a vague sense of how far you've got. A mixed pile can be imported with no
`--category` and given one per item when it's captured. Once every imported id is captured or
skipped, re-run `kb_scan.py` and `manifest.py diff` against the pile; if that finds nothing new to
triage, the first full sweep is done: replace the map's *Last full sweep: none yet (...)* with
today's date. Convert in priority order, marking
each `captured` as you go; `kb_scan.py` also flags byte-identical duplicates hiding under
different filenames, which a dumped-for-two-years folder always has.

**Pick the id scheme before importing, and never mix them.** `--id path` is readable and stable
until someone renames a file; `--id hash` survives any rename but changes when a file is edited or
re-exported. Settled archive you control → `path`. Inconsistently-named downloads → `hash`. Record
the choice in `manifest.json`'s `id_scheme`. With `hash` ids, an edited file gets a new id, so it
shows up as one missing id plus one new one rather than as a changed version, and nothing stamps it
for a connection re-read; do that re-read yourself.

## Provenance and staleness

Two fields per source carry provenance, universal in job and source-specific in spelling:

| Scheme | id | version token |
|---|---|---|
| `drive` | `drive:/folder/file` | `modifiedTime` |
| `git` | `repo@path` | commit SHA touching that path |
| `http` | canonical URL | `ETag`, else `Last-Modified`, else body sha256 |
| `file` | path from the pile root (or the first 12 hex of its sha256 if names churn) | `mtime`+size+sha256, as `kb_scan.py` writes it |
| `doi` | DOI | publisher version / preprint `vN` |
| `api` | record id | the API's own `updated_at` / revision |

Enumerate `version` alongside `id` at Step 1 and record it at capture
(`manifest.py status ID captured --file F --version TOKEN`). `manifest.py diff` then reports not
just what's *new* but what the KB already holds whose **source has moved since capture**, and
`--mark-stale` parks that as a re-capture queue `manifest.py pending` will show.

This is the difference between staleness being *detected* and being *remembered*. A capture date
proves nothing, and neither does a document's own due date — a live document gets edited on its
own schedule. Only the version token answers the question.

## Non-negotiables

- **Cite by document + section**, e.g. *(Unit 03 → ARE Framework)* or *(Smith 2024 → Methods)*.
  Verify the claim is in the file before citing it. If you first answered from memory, say so and
  go check. **This applies to the map's own facts section too** — it is read *instead of* the
  corpus, so an uncited fact there is the one nothing downstream will question. `kb_audit.py`
  warns on a bullet that cites neither a document nor an explicit KB-native origin, written
  *(KB-native: why)*.
- **Never edit the source layer.** Originals stay byte-identical; conversions are separate files.
  A re-capture of a new version replaces the original rather than editing it.
- **Never write connections into derived docs.** They re-generate; annotations die and create
  false diffs.
- **Triage every enumerated id** to `captured` or `skip`. `manifest.py import` parks the whole
  work list as `pending` in one shot so nothing stays invisible.
- **Distinguish corpus knowledge from outside knowledge.** If the material doesn't cover it, say
  so plainly, then answer from general knowledge and label it as such.
- **Record preferences the moment they're stated.** A correction given once should stick forever —
  write it into the project's `CLAUDE.md` as a rule with an example, never leave it in session
  memory only.
- **Flag gaps honestly.** The "not yet captured" list is a feature. A KB that hides its holes
  produces confident wrong answers.
- **Write back what reality taught you.** When an answer or draft gets checked against the world,
  record the outcome and trace every miss to a cause — a misread doc, an uncaptured source, or two
  things conflated. Gaps that cost something get captured first.

## Reference files

- `${CLAUDE_SKILL_DIR}/references/architecture.md` — the four layers, what belongs where, and why
  the edit rules differ per layer.
- `${CLAUDE_SKILL_DIR}/references/capture-loop.md` — the 8-step ingest→file→index→connect loop.
- `${CLAUDE_SKILL_DIR}/references/connections.md` — connection graph: types, file format, the
  spine, retrieval discipline.
- `${CLAUDE_SKILL_DIR}/references/using-the-kb.md` — the payoff: answering discipline, drafting in
  the user's voice, task playbooks, and the verified-outcome feedback loop.
- `${CLAUDE_SKILL_DIR}/references/conventions.md` — naming, frontmatter, index tables, anti-drift
  rules, what earns a folder.
- `${CLAUDE_SKILL_DIR}/templates/` — what `kb_init.py` renders into a new KB (its `{{...}}`
  placeholders are filled there); the document template lands in the KB as
  `templates/TEMPLATE-document.md`.

## Scripts

All but `kb_init.py` are copied into a KB's `tools/` at init, so a KB works without the skill installed.

| Script | Does |
|---|---|
| `kb_init.py` | Scaffolds the layers, indexes, manifest, templates, and tools. `--layout research\|course\|corpus\|project\|legal\|intel\|archive\|custom`, plus `--claim-types` and `--source-scheme`. |
| `kb_scan.py` | Enumerates a local pile into the Step-1 JSON, with `--id path\|hash` and duplicate detection. The on-ramp for material that already exists. |
| `manifest.py` | Capture status per stable id. `diff` a fresh enumeration (new ids **and** captured ids whose version token moved; `--mark-stale` queues them), `import` it as pending, `status` to triage, `pending`/`stats`/`check` to report. Re-capturing an already-captured id (with a new `--file` or `--version`) stamps `recaptured`, which `kb_audit.py` turns into a re-read-the-connections obligation until `reviewed ID`. `upcoming list/add/remove/touch` for items with no id yet. One source, several derived docs: `--file` plus `--also` (`--no-also` resets them). `--withdrawn DATE` records a source removed upstream. |
| `kb_index.py` | Generates the index tables from the documents' own frontmatter (`title`/`short_title`, `type`, `covers`). One `## Index` by default, ordered by folder; `audit.indexes` declares several, each scoped to its own `dirs` and keyed on any frontmatter field. Reads existing rows **by header**, so adopting a hand-written table of any shape preserves its summaries, or refuses `--apply` rather than drop one (see `references/conventions.md`). Default run reports drift and exits non-zero; `--apply` rewrites. Folded into `kb_audit.py`. |
| `kb_audit.py` | Whole-KB health check: manifest entries whose files are missing, stale index rows, orphan docs, missing version tokens, missing frontmatter, unfilled TODOs, stale sweep date, gap entries nobody re-read since the last sweep, unindexed or malformed connections, themes owed a spine line, an oversized map, a leftover map Index after a split, verification-log rows with no cause, connections citing a re-captured doc nobody re-read, an Index that disagrees with the documents, uncited facts in the map, dead links. `--strict`, `--json`. |
| `check_links.py` | Link/anchor linter on its own (folded into `kb_audit.py`). |
| `kb_sync.py` | Refreshes a KB's `tools/` from the skill, resolved from `--skill-dir` if given, else **vendored-first**: `<kb-root>/.claude/skills/knowledge-base/`, then `$KB_SKILL_DIR`, then `~/.claude/skills/knowledge-base/`, then the plugin install. The copies are what make a KB portable; this is what stops them rotting. |

**A KB built last year runs last year's tools.** That's the price of copying them in, and
`kb_sync.py` is how it's paid. A KB that travels (a repo others clone) should **vendor the skill**
at `<kb-root>/.claude/skills/knowledge-base/` — then the skill resolves for anyone who opens the
KB with no personal install, and `kb_sync.py` refreshes from that copy by default. It reports
drift, `--reverse` diffs a locally-edited copy so the change can go upstream, `--apply` refreshes.
If a KB needs different behavior, that belongs in the skill or in `manifest.json` config — never
as a local edit to a copied script, which the next upgrade silently overwrites.
