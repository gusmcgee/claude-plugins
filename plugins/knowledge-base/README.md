# knowledge-base

A Claude Code plugin that turns a pile of material into a knowledge base that answers questions
with citations. It works for a research project, a course, a legal or policy corpus, competitive
intel, a personal archive, pretty much any body of sources you keep coming back to.

It's deliberately small. Everything is plain Markdown, a `CLAUDE.md` map, a JSON manifest that
tracks what's been captured, and seven Python scripts that only use the standard library. No
database, no embeddings, no framework. You talk to Claude in plain English and it runs the KB, so
you never have to learn a command.

## Install

```
/plugin marketplace add gusmcgee/claude-plugins
/plugin install knowledge-base@gusmcgee
```

It's built for Claude Code only.

## First run

Say something like "set up a knowledge base for my thesis sources in ~/thesis-kb". The KB is just a
folder you pick. After that, open Claude Code in that folder, since that's what loads the KB's
`CLAUDE.md` and lets a new chat pick up where the last one left off.

Claude does the reading and converting itself, using whatever access your session already has (files
on disk, the web, any connectors you've set up), and it asks you when something needs a login or a
download only you can do. The scripts only handle bookkeeping, so all they need is Python 3.9 or
newer. The skill itself loads in any Claude Code session with the plugin enabled when you ask for KB
work. [Starting one](#starting-one) below walks through what setup asks you.

A KB from the research layout ends up looking roughly like this (the content folders change per
layout):

```
thesis-kb/
  CLAUDE.md            the map
  UPDATE-PLAYBOOK.md   how an update runs for this KB
  sources/             originals, plus manifest.json and SOURCES.md
  papers/ notes/ ...   one folder per kind of material (notes/ holds Claude's own reading notes)
  connections/         connection files and their index, CONNECTIONS.md
  my-work/             your drafts
  templates/           what a new doc or connection starts from
  tools/               six maintenance scripts (kb_init.py stays with the plugin)
```

## Four layers

The folder names change per project, but the layers don't. What makes this work is that each layer
has its own rule: originals are never edited, derived docs get rebuilt from them whenever needed,
connections can't be rebuilt so they're kept and only ever edited by hand, and your own work is
yours. In every diagram here, yellow is you and your own work, blue is Claude, teal is a script
Claude runs and purple is a file in your KB.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/layers-dark.png">
  <img alt="Four layers. CLAUDE.md, the map, is always in context; its index rows point into the derived docs and its spine points into the connections. L1 sources are never edited and get converted into L2 derived docs, which can be rebuilt any time. L3 connections are built across the derived docs and are the one layer that can't be rebuilt. L4 is your own work, written from all three and never cited as a source. manifest.json and SOURCES.md track the sources, and tools/ holds six maintenance scripts copied in at setup." src="docs/img/layers-light.png">
</picture>

`CLAUDE.md` is the only file that's always in context, so it's kept a map, not a copy. Its index has
one row per document with a one-line summary (past about a hundred docs, Claude splits it so the map
keeps one row per folder and each folder gets its own `INDEX.md`). That summary comes from the
document's own `covers:` line (a field at the top of the file), so it's written once, and the audit
(`kb_audit`, the script that checks the KB's rules) flags any row that disagrees with its file. The
spine is a short list in the map of the threads that keep showing up across documents, each one
linking to its connection files. The map also keeps a short known-gaps section for what isn't
captured yet, and a verification log of answers that got checked against reality.

Originals never change, and each one becomes one or more clean Markdown docs that can be rebuilt
from it, so re-converting a changed source is a non-event. The connections are the one thing you
can't rebuild, which is why they get their own folder, with an index file called `CONNECTIONS.md`,
instead of notes written inside the derived docs. A re-conversion would wipe those notes. Folders
are split by kind of material (papers, slides, cases), never by topic, since topics get discovered
after filing and every document belongs to several. Some layouts also get a folder for docs Claude
writes itself, like reading notes or memos. Those get indexed like everything else, but they don't
come from one source, so like connections they can't be rebuilt. `templates/` in the skill shows
what a document and a connection look like.

`manifest.json` says what's captured, pending or skipped, which captured sources changed upstream,
and what's expected but not out yet, and
`SOURCES.md` says where to re-fetch each source. They're separate on purpose. One is a checked list
you diff against reality and the other is notes a person reads when something needs re-fetching.
Six of the seven scripts get copied into `tools/`. The seventh, `kb_init.py`, is the one that does
the copying, so it stays with the plugin.

## One update, start to finish

Here's what happens when you say "run an update", followed through the four places the work
happens. You only show up at the start and the end. The commands and flags in these diagrams are
what Claude runs, not you.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/journey-dark.png">
  <img alt="One update moving between four lanes: you, Claude, the scripts Claude runs, and the files in your KB. You ask. Claude lists every source, manifest.py diffs that list and imports the new ones as pending, Claude fetches each one, files the original and converts it, manifest.py marks it captured with its version, Claude writes summaries and fixes the gap lists while kb_index rewrites the index, Claude records connections, and kb_audit runs until clean, then Claude commits the update and reports back to you." src="docs/img/journey-light.png">
</picture>

The numbers along the top are the steps of the capture loop, the eight-step procedure the skill
follows for every update. Every update lists
the whole source with each item's version token (a Drive modified time, a commit SHA, an ETag),
not just what looks new, because sources don't release in order and a "next item" guess skips
things. Everything new gets parked in the manifest as pending right away, so anything it runs out
of time for is a recorded gap instead of a forgotten one.

Step 6 is the one people skip under time pressure, and skipping it is what kills a KB. Claude writes
each new doc's `covers:` line and updates both gap lists (the map's and the manifest's), and
`kb_index` rebuilds the index rows from those `covers:` lines. The audit fails on any captured file
that never made it into the index, and it warns on any manifest gap entry nobody re-checked since
the last update, since a gap entry reads as true forever even after an update captured it.

Dashed boxes and lines only happen sometimes. `kb_scan` is for material that's already on disk, a
theme only gets a spine line once three or more connections share it, and the fix loop at step 8
runs until the strict audit (the thick border, the check that enforces the mechanical rules) comes
back clean. Then Claude commits the update as one local commit, and `manifest.py pending` shows
anything still left. The scripts live inside your KB
in `tools/`, so the KB keeps working even without the plugin installed.

## Just say what you want

You don't need to know any of the commands. These are examples, not a fixed list. Claude matches
on what you mean, not the exact words.

| You say | What happens |
|---|---|
| "set up a KB for my thesis sources" | It scaffolds one, then fills in the parts that are specific to your project |
| "I already have 200 PDFs in this folder" | It scaffolds, then scans the whole pile into the manifest as pending before converting anything |
| "run an update" or "grab the new stuff" | It follows your KB's `UPDATE-PLAYBOOK.md`, which is the capture loop above written for your actual sources |
| "add this paper" | It fetches, converts, files and indexes that one source |
| "how does X relate to Y?" | It answers from the files and records the connection on the spot |
| "do we have anything on X?" | Yes with a citation, or no and an offer to capture it |
| "what's left?" | Counts, what's blocked and what matters most, in plain words |
| "is the KB current?" | It runs the audit and checks what's still pending, then reports the drift and fixes what it can |
| "clean this up" | It runs the strict audit (which fails on warnings too), fixes what it finds and re-runs it to prove it |
| "that's wrong" | It opens the file and checks before agreeing or pushing back. If the KB was wrong, it fixes the doc, or if two things got conflated, records a contrasts connection (a note that they differ, and how) |
| "update the tools" | It refreshes any of the KB's scripts that have drifted from the skill, and tells you when your map and playbook predate newer templates so the new parts can be merged in |
| "write the memo" | It drafts in `my-work/` from the corpus, sourced only from what's captured, and saves it with the sources it used |
| a correction or a preference | It writes it into your KB's `CLAUDE.md` as a rule in the same turn, so you never say it twice |

## Answering from the files

Retrieval goes in a fixed order, built so the cheap step usually ends the search. The map and the
spine are already in context, so consulting them costs nothing. Grey boxes are side
branches, what happens instead when a step comes up short.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/answer-dark.png">
  <img alt="A question goes to the map, already in context, whose index row says which file to open, then the spine, also in context, which shows whether the question touches a thread across documents. Only for a thread does CONNECTIONS.md get opened; otherwise Claude goes straight to the file. Claude opens the file and checks the passage, and the answer cites document and section. If a row is too vague to pick a file, Claude fixes the doc's covers line, re-runs kb_index and keeps going. If the file doesn't cover it, Claude says so plainly, labels general knowledge, files the source as pending and offers to capture it." src="docs/img/answer-light.png">
</picture>

Every answer from the KB names a document and a section, like *(Smith 2024 > Methods)*, and gets
checked on the page before it goes out. If an answer started from memory, it says so and goes and
checks. A confident answer over a known hole is the worst thing a KB can do, because it ruins the
reason to trust every good answer, so "the KB doesn't cover this" is a normal answer here. A
question the KB should have been able to answer becomes a capture request, not a shrug.

## When a source changes

Live sources get edited in place, and a capture date doesn't tell you whether something changed. So
every source should carry a version token (a Drive modified time, a commit SHA, an ETag, or a hash
of a file's contents), recorded at capture, and the manifest compares it on every update. For files
only the hash counts, so copying your pile to a new laptop doesn't make everything look changed.
The same check lists anything the KB holds that's gone missing from the source, since a deleted or
renamed source would otherwise keep getting cited as current, and it points out when a missing file
looks like a rename, a move or a file put back to an older version.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/stale-dark.png">
  <img alt="manifest.py diff with --mark-stale sees a captured source's version token moved and adds it to the stale queue in manifest.json, while it stays marked captured. Claude re-captures it, and manifest.py status with the new --version takes it off the queue and stamps it recaptured. Claude re-reads every connection, note and project fact citing it and fixes or deletes the ones that no longer hold, and manifest.py reviewed clears the stamp. If the re-read gets skipped, kb_audit flags connection-decay on each one that cites it, on every run, until it happens." src="docs/img/stale-light.png">
</picture>

The tricky part is the connections. Re-capturing rewrites the derived doc but leaves the connections
that cite it alone, and their links usually keep working even after the claim they support stops
being true. Since nothing is broken, nothing complains. So re-capturing a source stamps it as
needing review, Claude re-reads each citing claim itself, not just the link, and `manifest.py
reviewed` clears the stamp. (`diff`, `status` and `reviewed` are all subcommands of the one
`manifest.py` script.) The same goes for Claude's own notes and the project facts in the map, since
they cite docs too. If that step ever gets skipped, the audit keeps flagging everything that cites
the doc until it's done (dashed, because it only happens when the re-read was missed).

## Learning from what got checked

The most valuable entries get written after an answer is checked against reality, like a graded
answer, a challenged claim or a draft that came back with comments. That outcome isn't in any of the
sources, and it's gone within a day if nobody writes it down.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/feedback-dark.png">
  <img alt="You report how an answer or draft did. Claude logs the outcome in the verification log and traces every miss to a cause. A misread means fixing the derived doc. A source that was never captured gets captured, with gaps that cost something promoted first. Two things conflated becomes a contrasts connection, the most valuable kind. kb_audit flags an outcome logged with no cause." src="docs/img/feedback-light.png">
</picture>

The outcome goes in the verification log in the KB's `CLAUDE.md`, and the cause is the part that
carries over to the next question. A "contrasts" connection is one that marks two similar-looking
things as genuinely different, which is exactly where mistakes get made. Every new KB's `CLAUDE.md`
also ships with a list of the usual reasoning failures (answered from memory, inferred from a
filename instead of reading the file, treated a due date as proof something is current) so it
doesn't have to find them the hard way. The audit box is dashed here for the same reason as above:
it only fires when a log row is missing its cause.

## Starting one

Most KBs don't start empty. They start as a folder someone's been dumping into for two years. Either
way the setup starts the same, and Claude only asks what it can't figure out on its own.

1. **You tell it** what the material is, how it arrives, and what you'll do with the KB (write
   papers, answer questions, study). That last answer decides what the converted docs look like.
2. It picks a layout (research, course, corpus, project, legal, intel, archive or custom) and
   scaffolds the folders, the map, the manifest, the templates and the scripts. It also puts the
   folder under git (setup commits nothing; each update ends with its own commit) and lets the KB's own scripts run without
   permission prompts.
3. It writes the map for your project: what the KB is for, the project facts and the folder map,
   adding a folder for any kind of material the layout lacks (your own drafts or correspondence,
   say).
4. It fills in the update playbook with how your material actually shows up (a website, a Zotero
   folder, an inbox, a shared drive, an API).
5. It checks that the id scheme the layout guessed gives stable ids (never titles, since sources
   rename things) and that the version token matches your real source.
6. It writes down the kinds of claim your material mixes and which one outranks which, like what a
   client asked for versus what a standard requires.
7. It runs the strict audit until no placeholder is left.
8. If you already have a pile, it scans the files in it (documents, slides, spreadsheets,
   recordings, zips) into the manifest as pending and flags duplicate files hiding under different
   names. A recording with no transcript stays pending, with a known-gaps line, until you supply one. Then it converts in priority order, so the
   work is a shrinking list instead of a vague sense of progress.

## Ground rules

- **Every answer from the KB cites a document and a section**, checked on the page first. That
  includes the project facts in `CLAUDE.md`, since they get read instead of the sources, so each
  fact cites a document or is marked as a decision you made rather than something a source says.
- **Originals are never edited.** Conversions are separate files.
- **Connections never go inside derived docs**, since re-converting would wipe them.
- **Every source gets triaged** as captured, skipped, or left pending on purpose with a reason and
  a known-gaps line. Nothing sits there unaccounted for.
- **Outside knowledge gets labeled.** If the KB doesn't cover it, it says so before answering from
  anywhere else.
- **A preference you state once sticks.** It goes into the KB's `CLAUDE.md` as a rule right away.
- **Gaps get flagged honestly.** The "not captured yet" list is a feature.
- **It never reports a clean audit it didn't run.** Claude runs the checks itself and shows you
  what they said.

## What's in here

- `skills/knowledge-base/SKILL.md` is the skill itself.
- `skills/knowledge-base/references/` covers the four layers, the capture loop, connections,
  conventions, and using the KB (answering, drafting and learning from checked answers).
- `skills/knowledge-base/scripts/` has the seven scripts. `kb_init.py` scaffolds a KB and copies the
  other six into its `tools/` folder. `kb_sync.py` reports where those copies have drifted from
  the skill and, with `--apply`, refreshes them (from an explicit `--skill-dir` if given, else a
  copy vendored inside the KB, then `$KB_SKILL_DIR`, then your personal skills folder, then the
  plugin), since a KB built last year otherwise keeps running last year's tools. It also tells you
  when the KB's map and playbook were made from older templates.
- `tests/test_scripts.py` has regression tests for the scripts (`python3 -m unittest` from the plugin folder).
- `skills/knowledge-base/templates/` has starting points for the KB's Markdown files: the map, the
  update playbook, the sources list, the connections index, a document and a connection.
- `docs/explainer/` builds the diagrams above (`python3 docs/explainer/render.py`, needs Chrome).

## License

MIT
