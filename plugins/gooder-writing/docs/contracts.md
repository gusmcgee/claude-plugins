# Script contracts (v1)

What every script in `skills/gooder-writing/scripts/` accepts and prints, and the shape of every file
two scripts share. `DESIGN.md` says what the skill does; this file says how the pieces talk. A
builder works only from this file, `DESIGN.md` and the code in `scripts/gooder/`. Change a contract
here first, in the same commit as the code.

## Conventions

- **Python 3.9+ (the version macOS ships), standard library only**, plus git and the `claude` CLI. No third-party imports.
- **Layout.** `state.py` is a thin dispatcher over the `gooder` package. `judge.sh` is
  `exec python3 -m gooder.judge "$@"` with `scripts/` on `PYTHONPATH`. The three guard scripts are
  standalone CLIs that may import `gooder`.
- **Profile argument.** Every command that touches the profile takes `--profile DIR`. Scripts expand a
  leading `~` themselves (`gooder.paths.resolve_profile`). SKILL.md passes `${user_config.profile_dir}`.
- **Output.** Unless a command is marked *text*, it prints exactly one line of JSON on stdout. Success
  has `"ok": true`. A handled failure prints `{"ok": false, "error": {"code": "<code>", "message":
  "<plain words>"}}` and exits 1. Bad arguments exit 2 with argparse's message on stderr. Nothing else
  goes to stdout. *Text* commands print the text and nothing else, and on failure behave as above.
- **Error codes** are short kebab-case strings, stable across versions: `no-profile`,
  `setup-incomplete`, `not-found`, `pair-not-found`, `pair-ambiguous`, `invalid-file`,
  `outside-profile`, `git-failed`, `budget-spent`, `self-test-failed`, `claude-failed`,
  `missing-tool`, `not-implemented`, `refused`, `interrupted`. Add new ones here.
- **Writes.** Every write under the profile goes through `gooder.store` (atomic temp file plus
  `os.replace`, refusing any path that resolves outside the profile). This is what DESIGN.md means by
  "goes through `state.py`". No script writes anywhere under `${CLAUDE_PLUGIN_ROOT}`.
- **Commits.** Only `gooder.store.commit` runs `git commit`, with a one-line message. `drafts/` and
  `.intake/` are untracked (the template's `.gitignore`).
- **Text in, text out.** Text passes between the model and scripts as files or stdin, never as
  arguments, and scripts print text for the model to copy. Every argument that names an input file
  (state.py's `FILE` arguments, the guard scripts' text, original, source and fixes files,
  `judge.sh audit --claims`) also takes `-`, meaning stdin: the skill can't use the Write tool
  without a permission prompt, so it pipes text through a quoted heredoc. Stdin is read as exact
  bytes, handled as that file's would be; at most one `-` per command (exit 2 otherwise).
  Every structured input (pairs, fixes, claims, tags, presets, voice entries, charset rules, checkpoint data) is
  read by `gooder.structured`: JSON, or else the block-style YAML subset its docstring defines.
  The skill sends YAML, since Claude Code asks before any command whose text has an opening brace
  followed by a quote, even inside a quoted heredoc. Shapes below are written as JSON.
  `{old, new}` pairs are a file: `[{"old": "...", "new": "..."}]`; each `old` must occur
  exactly once in the current text, applied in order.
- **Time** is UTC ISO 8601 with seconds (`2026-12-15T20:41:07Z`). **Hashes** are hex SHA-256 of the
  UTF-8 text with line endings normalized to `\n` and trailing whitespace dropped.
- **Scratch** (working copies, audit dirs) lives in `gooder.paths.scratch_root()`, a per-user folder
  under `$GOODER_SCRATCH`, `$TMPDIR` or `/tmp`, created with mode 0700 and refused if another user
  owns it or it isn't private.
- **The `claude` binary** is `$GOODER_CLAUDE` if set, else `claude` on `PATH`. Tests point it at
  `tests/support/fake_claude.py`.
- **Subprocesses** always get stdin explicitly (`input=` or `subprocess.DEVNULL`), never the
  caller's, also when the command read a `-` argument: a child that reads an inherited stdin can
  hang or take stray input.

## Shared files

### Profile layout (v1)

```
profile/
  .gitignore            drafts/ .intake/
  .setup-state          JSON, present only while setup is running
  voice.md
  presets.md
  samples/<id>.md
  negatives/shared.md   v1 has one shared negative control
  style.json
  charset.json
  judge.json
  queue/<id>.md
  left-out.json         {staged-text hash: file name} for files an add left out or skipped, so a later collect skips them
  drafts/               untracked
    index.json
    <piece id>/state.json
    <piece id>/v<n>.md         the clean copy shown to the person
    <piece id>/.private/v<n>.md  copy only state.py writes; the edited-in-place baseline
    <piece id>/input.md        a refine piece's original input
    <piece id>/sources/        sources the person gave, as text
    finals/<version id>.md     kept finals (v1), outside pruning
    finals/<version id>.baseline.md
    offers.json                offers and notes already shown (`state.py offers`)
  .intake/<run id>/     untracked staging for setup and adding samples
```

### Front matter (samples, queue, negatives)

A file starts with `---\n`, then one `key: value` per line, then `---\n`, then the body. Values are
JSON scalars (`"text"`, `true`, `false`, `null`, numbers) or a bare word matching
`[A-Za-z0-9_.-]+`, read as a string. No nesting, lists or multi-line values. `gooder.frontmatter`
parses and writes this subset and rejects anything else.

**Sample** (`samples/<id>.md`), body = the staged text minus the lines its `cut` took out, exactly as the person wrote it:

| key | type | notes |
|---|---|---|
| `id` | slug | `[a-z0-9-]+`, unique, equals the file stem |
| `date` | string or null | `YYYY-MM-DD` or `YYYY-MM` or `YYYY` |
| `provenance` | `original` or `assisted` | |
| `source` | string | |
| `converts` | bool | |
| `register` | `casual`, `neutral`, `formal` | |
| `audience` | `self`, `friend`, `peer`, `superior`, `junior`, `public`, `unknown` | |
| `length` | `short`, `medium`, `long` | computed from the body: < 150, 150-600, > 600 words |
| `genre` | string | lowercase label; in v1 the cell |
| `why` | string | one line |
| `refine_only` | bool | optional; `true` keeps it out of human controls (a kept refine original) |
| `signoff` | string | optional; the closing and name exactly as the body has them (line breaks as `\n`), from the tag pass |
| `staged_hash` | string | hash of the staged file before its cuts (`text_hash` of its stripped text), so the same file isn't collected or added again |

**Queue item** (`queue/<id>.md`): `id`, `piece`, `kept_at`, `provenance` (always `original`),
`source`, `converts`, `genre`, `register`. Body = the stored refine input.

**Negative control** (`negatives/shared.md`): `id: shared`, `provenance: generated`,
`source_sample`, `model`, `cli_version`, `built_at`. Body = the generated piece.

### presets.md

Human-readable, machine-parsed by `gooder.formats.presets`. One `## <name>` section per preset, then
`- key: <JSON value>` lines; anything else in a section is a parse error.

```
# Presets

## Work email
- id: "email"
- cells: ["email"]
- signoffs: {"neutral": "Thanks,\nG", "formal": "Best,\nGus"}
- structure: ["opens with the ask", "signs off with first name only"]
- length_target: null
```

`cells` are genre labels in v1. `signoffs` maps register to the full sign-off as written.

### voice.md

```
# Voice

## Base voice
- Uses contractions everywhere. {"kind": "derived", "key": null, "evidence": 12, "sources": ["s-03"]}

## Preset: email
- Never says "circle back". {"kind": "stated", "key": "avoid:circle back", "evidence": 1, "sources": [], "qualifier": {"register": "formal"}, "at": "2026-12-15T20:41:07Z"}
```

Sections are `## Base voice` and `## Preset: <preset id>`. Each entry is one line, `- <trait> <JSON>`,
the JSON object running to the end of the line. Fields: `kind` (`derived`, `learned` or `stated`),
`key` (observation key or null), `evidence` (int), `sources` (sample ids), optional `qualifier` (any
of `genre`, `audience`, `register`), optional `at` (stated entries; most recent wins), optional
`not` (`true` for a stated "not this" entry). `state.py voice show` prints the traits without the
JSON, qualifiers in words, leaving out entries a covering entry of the same family always beats.

Entries conflict when they share a family: the key's prefix for `signoff:` (the full sign-off as
written), `signoff-closing:`, `signoff-name:` and `length:` (kept as written), else the whole key
lowercased with the spacing after its colon collapsed (stored that way), else the trait for a null
key. A stated entry has at most one of `genre` and `audience`, plus optionally `register`. For
narrowness a
`register` qualifier ranks below a preset's section, as a register section would; a `genre` or
`audience` qualifier ranks above it. A `not` entry's trait names what doesn't apply ("Avoids
'circle back'", qualified to friends); when it wins its family, the family drops for that request.
`voice state` and `voice forget` rewrite `style.json`'s `avoid` from the stated `avoid:` entries
(creating `{"version": 1, "avoid": ...}` if there is no `style.json` yet).

### charset.json

`{"banned": [chars], "warned": [chars], "exempt_quoted": bool}`. The template bans U+2014, U+201C,
U+201D, U+2018, U+2019, U+2026 and U+00A0, warns nothing, and sets `exempt_quoted` true.

### style.json

```json
{
  "version": 1,
  "corpus": {"ranges": {...}, "vocab": {...}, "contraction_habit": "contracted", "windows": 40},
  "presets": {"email": {"ranges": {...}, "vocab": {...}, "contraction_habit": null, "windows": 14,
                        "thin": false}},
  "avoid": {"base": [{"phrase": "circle back", "qualifier": null, "at": "..."},
                     {"phrase": "circle back", "qualifier": {"audience": "friend"}, "at": "...", "lift": true}],
            "presets": {"email": [{"phrase": "hey", "qualifier": {"audience": "superior"}, "at": "..."}]}}
}
```

`avoid` items come from stated `avoid:` entries; `qualifier` is null or holds any of `genre`,
`audience`, `register`, and `at` is the entry's time. A `lift: true` item is a stated "not this"
entry that cancels an avoid of the same phrase for the requests it covers ("avoid X except with
friends"). To resolve a request (its preset, genre, register, audience): take the phrase's items
from `base` and from the request's preset list whose every qualifier key matches the request (genre
labels compared as D5 compares them). The narrowest wins: an item with a `genre` or `audience`
qualifier, then one from the preset's list, then one with a `register` qualifier, then base; among
equally narrow items the newest `at` wins. The phrase is avoided when the winner isn't a lift. So a
matching lift cancels an avoid when it is narrower, or equally narrow and newer; an older narrower
lift still wins, as in `voice.md` precedence. Entries that never win for any request are left out.

`ranges` maps `sentence_length`, `paragraph_length`, `contraction_rate` and `punct_per_1000.<mark>`
to `[p10, p90]`, or is `null` when there are fewer than 10 windows; a single feature is null when
fewer than 10 windows measure it (`contraction_rate` needs a contractible spot). `paragraph_length`
leaves out paragraphs under 4 words (greetings, sign-offs) unless a window has no longer one. Marks
are named: `period`, `comma`, `semicolon`, `colon`, `question`, `exclamation`, `parenthesis`,
`quote`, `em_dash`, `en_dash`, `spaced_hyphen`, `ellipsis`, `slash`, `ampersand`. `vocab` has
`fillers`, `intensifiers`, `hedges` and `punct` (mark names), each a sorted list.
`contraction_habit` is `contracted`, `expanded` or null. `thin` marks a preset with fewer than 3
originals; the guard uses the corpus's sets for it. `avoid.base` holds base voice's items and
`avoid.presets[id]` that preset's own; a check against a preset uses both. `style_guard.py` resolves
the list by the rule above (`gooder.style.resolve_avoid`). `compute` carries the block through
unchanged; `voice state` and `voice forget` write it.

### judge.json

```json
{"cli_version": "2.1.345", "result": "pass", "inconclusive_runs": 0, "tested_at": "...",
 "disallowed_tools": [], "disabled_plugins": ["gooder-writing@gusmcgee"],
 "agents_md_config_hash": "<hash or null>", "rewrite_model": "claude-opus-5-5", "error": null,
 "isolated_agents": ["claude", "Explore", "general-purpose", "Plan", "web-fetch"],
 "negative_failed_cli": null}
```

`result` is `pass`, `fail`, `inconclusive` or null (never run). `isolated_agents` is the agent list
the passing isolated probe's init event reported. The init event names agents without saying which
are built in, so every later isolated call's `agents` must be a subset of this list.
`negative_failed_cli` is the CLI version a `judge.sh rewrite` call failed on (DESIGN.md: one build
attempt per CLI version), else null.

### Piece state (`drafts/<piece id>/state.json`)

```json
{
  "id": "p-20261215-204107-a1b2", "created": "...", "posture": "ghostwrite",
  "genre": "email", "register": "neutral", "audience": "superior", "context_key": "landlord",
  "primary_preset": "email", "voice_source": {"kind": "preset", "id": "email"},
  "low_confidence": false, "named_file": null, "tier": "standard",
  "d5_ids": ["s-03", "s-11"],
  "versions": [{"id": "p-...-v1", "n": 1, "parent": null, "hash": "...", "created": "..."}],
  "lineup": null,
  "judge": {"calls": 0, "replacements": 0, "rounds": [], "best": null, "revision_calls": 0},
  "audit": {"audits": 0, "reaudits": 0, "claims": []},
  "range_log": [], "offers": {}, "input_pasted": null
}
```

`lineup`, once chosen: `{"human_control": {"id": "s-07", "text": "..."}, "negative": {"id":
"shared", "text": "..."}, "excerpt": {"version": "...", "start": 0, "end": 812}}`. Each judge round
records `{"version", "judges": [{"order": "DHN", "p_ai": {"draft": 40, "human": 22, "negative":
81}, "valid": true, "fixes": [...], "error": null}], "gap": 18.0, "revision": false}`. `order` names
the role in A, B and C; a judge whose call failed its checks has `p_ai: {}` and `error` set; a
revision's round (`judge.sh judge --revision`) has `revision: true`; once one exists the judge
budget is closed (`judge` without `--revision` reports `budget-spent`). Each revision version gets
one call, and it returns no fixes (no fix round). `calls` counts the judge budget's calls (replacement included),
`revision_calls` the revisions'. `excerpt` is the span of the last judged version (the whole text
when it fits). `audit` gains `reaudit_log: [{"version", "revision": bool}]` at the first re-audit.

### Draft index (`drafts/index.json`)

```json
{"version": 1, "entries": [
  {"version_id": "p-...-v1", "parent_id": null, "piece_id": "p-...", "hash": "...",
   "cell": "email", "voice_source": "preset:email", "posture": "ghostwrite", "tier": "standard",
   "length_target": null, "context_key": "landlord", "created": "...", "path": "p-.../v1.md",
   "pruned": false, "fingerprint": null, "kind": "version", "final": null}
]}
```

`kind` is `version` or `refine-input`. A pruned entry has `path: null` and `fingerprint` set: the
sorted list of the first 8 hex digits of the SHA-256 of each lowercased word 3-gram. `final`, once
kept (v1): `{"path": "finals/<id>.md", "baseline": "finals/<id>.baseline.md", "source": "...",
"converts": true, "register": "neutral", "banned_used": [], "kept_at": "...", "learned": false}`.
Pruning keeps every version of the last 30 pieces by creation time; entries with `final` set keep
their files.

### .setup-state

`{"step": <last completed step>, "run": "<intake run id or null>", "data": {...}, "format": 2}`.
`data` holds what a resumed step needs (proposed presets, confirmed charset rules); each `setup
checkpoint --data FILE` merges the file's top-level keys into it. `format` 2 marks a setup whose
staged files are kept as collected: `setup init` and `setup collect` write it, and a checkpoint
keeps whatever the file has. A state without it comes from a version before 0.2.0, which rewrote
the staged files at step 2. `setup collect` sets `run` while setup is running, and first deletes the
samples the previous run's `samples add` wrote (its manifest's `added`), so a collect redone during
setup never stores the same writing twice; it also lowers `step` to 1 at most, so a resume vets and
tags the new run.

### Intake runs and the tags file

`setup collect` stages each usable file's text under `.intake/<run>/files/` and lists them in
`.intake/<run>/manifest.json`. An email gives its plain-text body (an email is a `.eml`, or a text
file whose opening header block, ended by a blank line, has a `MIME-Version`, `Content-Type` or
`Content-Transfer-Encoding` field; From/To/Subject lines alone never make a file an email, so a
memo's header and a sent-mail export's header stay for the tagger), decoded strictly (no or an ASCII
or Latin-1 declared charset tries UTF-8, then cp1252; any other tries it, then UTF-8; else the file
is unreadable) and unflowed when `format=flowed`; its manifest entry keeps the email's From as
`from`, which `samples print --run` shows in the block's tag line. Kept refine originals in `queue/`
are staged first, named `queue/<id>`, outside the intake caps. A file is `rejected` when its text
equals a sample's (its body or its `staged_hash`) or an earlier file's, was left out or skipped by an earlier
add (`left-out.json`; not during setup, where a redo offers everything again, nor with `--retake`), or matches a stored
draft by the learn match threshold without matching a refine input better. During setup `samples
add` saves the entries it was given as the manifest's `tags`. `setup finish` deletes `.intake/`.

`samples add --tags FILE` takes a list with one object per staged file: `{"name", "drop":
true}` to leave it out, else `name`, `date` (optional; defaults to an email's Date), `provenance`,
`source`, `converts`, `register`, `audience`, `genre`, `why` and optional `signoff` (one unbroken
stretch of the text after its cuts), and optional `cut` and `confirm_cut`. The tagger's `unsure` and
`codepoints` are accepted and ignored (during setup they're kept in the manifest's `tags`). `id`,
`length` and `staged_hash` are computed. A queue item's `provenance`, `source` and `converts` come
from the queue file, and its `genre` and `register` unless the entry gives them. Problems with any
entry fail the whole add, listing all of them. During setup, adding a run again replaces the samples the
run added before, so corrections from the tag pass re-run the same command; outside setup, add
deletes the run's `.intake/` folder, so confirm the tags first. Queue files are deleted once added,
dropped or skipped (a skipped one's reason says so). A written add records each dropped or skipped file in
`left-out.json` and takes back any it now keeps.

`cut` lists the lines of the staged file the person didn't write, as `[{"from": n, "to": n,
"reason"}]`: 1-based inclusive line ranges, as `samples print --numbered` numbers them, that must
lie inside the file and not overlap (any order). `reason` is `quoted`, `forwarded`, `header`,
`signature`, `prompt`, `template` or `other`. Only `gooder.cuts` removes text: the sample is the
staged text minus the cut lines, byte for byte, and the staged file is never changed, so a rerun
cuts afresh. Where a run of cut lines starts and ends with a blank line between two kept non-blank
lines, its first line stays, so the paragraphs on either side keep one original blank line between
them. A cut set that would leave fewer than 3 words is a problem with the entry (drop the file
instead). Cuts that take out more than 40% of a file's words are held: the file isn't added and is
listed in `held` (and in `cuts` with `held: true`) until a rerun gives `confirm_cut: true` for it.
During setup the rest of the run is added as usual; outside setup an add with any held file is
`refused` and writes nothing, so run it with `--check` first. `--check` validates and reports exactly as the add would, writing and deleting
nothing, with `added` listing file names instead of ids.

## state.py

`state.py <command> [<subcommand>] --profile DIR [options]`.

| Command | Options | Prints |
|---|---|---|
| `detect` | | `{"state": "fresh"\|"resume"\|"ready", "resume_step": int\|null, "cleaned_tmp": bool, "edited_drafts": [version ids], "missing_tools": [names], "self_test_due": bool, "allow_rule": bool\|null, "queue": int}` |
| `refs print NAME` | `pipeline`, `humanize`, `verify`, `setup`, `learn`, `rules` | *text* |
| `setup init` | | `{"profile": path}` (step 0; refuses a non-empty folder with `refused`; `charset.json` is left to step 10) |
| `setup checkpoint` | `--step N [--data FILE]` | `{"step": N}`, writes `.setup-state` and commits; N is 0-11 |
| `setup finish` | | `{}`; deletes `.setup-state` and `.intake/`, and commits |
| `setup status` | | `{"setup": {"step", "run", "data", "format"?}, "recollect": bool, "intake": {"folder", "files": [{"name", "path"}], "tags"} \| null}`, what `.setup-state` holds, or `{"setup": null, "recollect": false, "intake": null}` when setup isn't running; `intake` is the run's absolute folder, staged files and saved `tags` (null before an add), null without a run; `recollect` is true when `format` is missing and `step` is 2, 3 or 4 (an older setup whose staged files were rewritten) |
| `setup collect` | `--folder DIR [--max-files 100 --max-words 30000] [--retake NAME]...` | `{"run": id, "files": [{"name", "words", "status": "ok"\|"unreadable"\|"over-intake"\|"rejected", "reason", "path"}]}`; a relative DIR is taken from the working directory; `--retake` stages only the files it names, left out before or not, and no queue items, and fails `not-found` on a name the folder doesn't have; `path` is the staged text for `ok` files, else null |
| `samples print` | `--run ID \| --ids a,b [--page N] [--numbered]` | *text*: samples in data blocks framed as `pick` frames them (`=== SAMPLE <id or "name"> [<code>] BEGIN: ... ===` to `=== SAMPLE <id or "name"> [<code>] END ===`, a fresh random code per call, a sample too long for one page split into parts), paged under 25,000 characters, last line `[page N of M]`; `--run` describes each block as a staged file that may hold text the person didn't write; `--numbered` (for the tagger) starts each line with its number and `\| `, and the word count in the frame still counts the text alone |
| `samples add` | `--run ID --tags FILE [--check]` | `{"added": [ids], "dropped": [names], "skipped": [{"name", "reason"}], "cuts": [{"name", "removed": {reason: {"lines", "words"}}, "words_before", "words_after", "share", "held"}], "held": [names], "marks": [{"name", "lines": [n]}], "label_hints": [{"label", "like": [labels]}]}`; skipped are duplicates and drafts found after the cuts; `cuts` lists every kept file with cuts, `share` the part of its words they take out, `held` true when they wait for `confirm_cut`; the top-level `held` names those files; `marks` gives, per kept file, the staged line numbers of kept lines that carry a marker of someone else's text (a line starting `>` but not `>>>`, `Sent from my `, or `Sent: ` with a clock time, an Original or Forwarded Message line, `Begin forwarded message:`, a line of underscores, a `-- ` line, an `On ... wrote:` line with a digit in it), flags only; a duplicate is skipped before any hold; label hints are likely-duplicate genre labels |
| `samples labels` | | `{"genres": [labels]}` from samples, index, voice qualifiers |
| `samples info ID` | | `{"id", "tags": {...}, "why", "path"}` |
| `samples list` | | `{"samples": [{"id", ...front matter, "refine_only": bool, "words": n, "path"}]}` by id, no bodies |
| `negatives show` | `[--id shared]` | *text*: first line JSON `{"ok": true, ...front matter, "words": n}`, then the text in one data block framed as `samples print` frames it, described as model-written text; `not-found` when missing |
| `presets derive` | | `{"presets": [{"id", "name", "cells", "originals": n, "thin", "registers", "observed_signoffs": {register: text}, "new": bool, "new_cells", "folded"}]}`; keeps existing presets and adds unowned cells; `folded` lists the new cells that joined because they had too few originals for a preset of their own |
| `presets write` | `--file FILE` (list of `presets.md` entries) | `{"presets": [ids]}`; validates every cell has one owner (`invalid-file`) and refuses a preset under the merge threshold unless it is the only one (`refused`); an omitted `signoffs`, `structure` or `length_target` keeps the current value; sign-offs only for registers the preset has originals in; after setup, existing presets may only gain unowned cells and new presets may be added (`refused` otherwise); no commit |
| `presets show` | | *text* |
| `voice show` | `[--preset ID] [--no-derived]` | *text*: base voice plus the preset's section, each derived trait marked with how many samples show it ("seen in N samples"); `--no-derived` leaves out derived entries (stated and learned only) |
| `voice write-derived` | `--file FILE` | `{"entries": n, "suppressed": n}`; replaces derived entries in the sections the file names, keeps learned and stated, drops traits an unqualified `not` entry suppresses |
| `voice state` | `--file FILE` (one entry) | `{"scope": {"preset", "qualifier", "genre_new", "similar_labels"}, "overrides": [{"trait", "key", "preset", "qualifier"}], "replaced": n}`, commits |
| `voice forget` | `--key K \| --trait TEXT` | `{"removed": n, "not_entry": bool}`, commits; `not-found` when nothing matches |
| `voice dump` | | `{"entries": [{"section", "preset", "trait", "kind", "key", "evidence", "sources", ...}]}` |
| `charset write` | `--file FILE` | `{}`, commits; each character may also be named as `U+XXXX` |
| `charset show` | | `{"source": "profile"\|"template", "charset": {...}}`; the template's rules until step 10 writes `charset.json` |
| `profile commit` | `--message TEXT` | `{"committed": bool, "commit": short sha\|null}`; stages everything `.gitignore` doesn't exclude and commits through `gooder.store.commit`; a message that isn't one non-empty line exits 2 |
| `pick` | `--genre G --register R --audience A --words N` | *text*: first line JSON `{"ok": true, "genre", "new_label", "primary_preset", "voice_source", "thin", "low_confidence", "ids", "signoff": {"text", "from", "closing", "name"}, "length", "avoid": [phrases]}`, then the samples in data blocks within the sample excerpt cap |
| `piece new` | `--posture P --genre G --register R --audience A --context-key K [--named-file F] [--input FILE [--pasted]] [--primary-preset ID --voice-source KIND:ID --low-confidence BOOL --d5-ids a,b]` | `{"piece": id}` |
| `piece show` | `ID` | the piece state as JSON, with each lineup slot's `text` replaced by its `words` |
| `piece find` | `[--context-key K] [--text FILE]` | `{"candidates": [{"piece", "context_key", "score": float\|null}]}`, best first |
| `working new` | `--piece P [--from-version V \| --from-file F]` | `{"path": working copy path}` (outside the profile and project) |
| `working apply` | `--piece P --pairs FILE` | `{"applied": n, "failed": [{"index", "code"}]}` |
| `working show` | `--piece P` | *text* |
| `version save` | `--piece P [--parent V]` | `{"version": id, "path": clean copy path}` |
| `version show` | `V` | *text* |
| `version pair` | `V --file F` | `{"mode": "edit", "old", "new"}`, `{"mode": "write", "text"}` or `{"mode": "unchanged"}` |
| `share` | `--piece P --version V [--against input\|parent]` | `{"rewritten_share": float}` against the refine input (default) or the text V's working copy started from |
| `learn stage` | `--text FILE [--cut FROM-TO:REASON]... [--page N]` | *text*, paged like `samples print`: each page starts with a JSON line `{"ok": true, "path", "removed": {reason: {"lines", "words"}}, "words_before", "words_after"}`, then page N of the staged copy with numbered lines, framed as `samples print --numbered` frames a sample (in parts when it spans pages), and ends `[page N of M]`. Given a copy it wrote and no `--cut`, it shows that copy again rather than writing a new one, so `path` and the numbers hold across pages |
| `learn match` | `--text FILE` | `{"match": {"version", "piece", "score"} \| null, "is_refine_input": bool}` |
| `learn keep` | `--version V --text FILE --source S --converts BOOL --register R` | `{"kept": version id, "first": bool}` |
| `queue keep` | `--piece P --source S [--converts BOOL]` | `{"queued": id, "size": n}` |
| `sources add` | `--piece P (--file F \| --text FILE) [--name N]` | `{"sources": [names]}` |
| `sources audit-dir` | `--piece P --version V` | `{"dir": scratch dir with draft.md and sources/}` |
| `offers` | `record --kind K --scope S \| check --kind K --scope S` | `{"shown": bool}` |
| `settings allow-rule` | | `{"allowed": bool, "path": user settings path}` |

`voice write-derived` reads `{"base": [entry], "presets": {"<preset id>": [entry]}}`, each entry
`{"trait", "key", "evidence", "sources"}`; a section the file leaves out keeps its derived entries.
`voice state` reads `{"trait", "key", "preset": id or null, "qualifier": {...}, "not": bool}` (key
required; `at` is set to now). It maps a genre qualifier to a label in use as D5 does, replaces an
older stated entry of the same family at exactly the same scope (`replaced`), and lists as
`overrides` the older, narrower stated entries of its family that still win for some requests.
`scope.genre_new` and `scope.similar_labels` (labels in use sharing a word) are present only with a
genre qualifier. A rule with both a genre and an audience qualifier is refused (`invalid-file`).
`voice forget --key` matches keys as the family rule compares them (case and spacing after the colon
ignored, except `signoff*` and `length:` keys, which must match as written); `--trait` ignores case
and spacing. It removes every match and records a stated `not` entry for each derived one.

`pick` maps `--genre` to a label in use (`genre`, `new_label`). `low_confidence` is true when no
preset owns the genre or no original anywhere is in the request's register. `thin` is true when the
voice source has fewer than 3 originals (`refine_only` ones count), or there is none. `signoff.text` is the
D4 winner among stated and learned `signoff:` entries, else the primary preset's for the register
(else its most common register's), with `from` `stated`, `learned` or `preset`; `closing` and
`name` are winning part-only entries for the drafter to apply, null when a stated full sign-off
beats them. `length` is the winning stated `length:` value or null. `avoid` is the sorted list of
phrases the request must avoid, resolved by `voice.md` precedence. Each data block is
`=== SAMPLE <id> [<tag>] BEGIN: ... ===`, the text, then `=== SAMPLE <id> [<tag>] END ===`, with
`<tag>` random per call. The D5 samples count looks only at the voice source's originals that aren't
`refine_only` (the possible human controls), and the last of those is never picked, so a human
control stays free; `refine_only` originals may be picked.

**Pieces and versions.** `piece new` records `pick`'s first line through its optional flags (they
default to null, null, false and `[]`); `--input` is required for `refine` and refused for
`ghostwrite`, and `--pasted` says it is the model's copy of text pasted into the conversation
(`input_pasted`: true, false for a file the person pointed to, null without input). The first `version save` sets `tier` (`extended` for ghostwrite of at least 300 words).
A working copy is `<scratch_root>/working/<piece id>.md`; `working new` with no source starts from
the refine input, else empty, and `--from-version` starts from the clean copy as it is now (in-place
edits included). `version save` saves the working copy; `--parent` defaults to the latest version.
`version show` and `version pair` use the private copy, the text as shown. `version pair` compares it
with F's current text; a missing or blank F, or a pair whose `old` would be more than half of F, gets
`write`. `working new` also keeps the text it started from as `<piece id>.base.md` beside the working
copy, and `version save` files it as `<version id>.base.md` and starts the next base from the saved
text; `share --against parent` compares with that, so in-place edits and formatter changes don't count
as the skill's rewrite, falling back to the parent's current clean copy. `piece find` with no option lists every piece still stored (score null); `--context-key`
scores by shared words, `--text` by the learn match measure, and only pieces scoring above 0 are
listed. `share` is `1 - matched words / words in the longer text`, by a word-level diff.

**Learning.** The text `learn match` and `learn keep` take is a pasted or pointed-to final as `learn
stage` wrote it; an in-place edit as is. `learn stage` reads an email (a FILE ending in `.eml`,
or a file or stdin with a MIME header block on top, as setup's intake decides), decoded strictly by
`gooder.eml` as setup's intake does (headers dropped; an undecodable body is `invalid-file`), and
anything else as UTF-8 text kept line for line (header-like lines on top stay, for the model to cut
as `header` if they aren't the person's), leaves out the `--cut` lines with the
`samples add` rules (`A-B` or a single line `A`, the same reasons, no overlaps, fewer than 3 words
left is `invalid-file`; nothing is held), and writes a fresh private file under
`<scratch_root>/finals/`. `path` is that file's absolute path, and its lines are the ones a second
`learn stage --text <path> --cut ...` numbers. When `is_refine_input` is true, `match` names the
refine input entry (`<piece id>-input`). `learn keep` refuses a refine input (`refused`) and a pruned version (`not-found`), stores the private copy as the
baseline, and, when the clean copy was edited in place, stores its current hash. `queue keep` tags
`converts: true` for a pasted input and takes `--converts` (required) for one read from a file; it is
idempotent per piece (queue id `q-` plus the piece id's stamp), refuses a ghostwrite piece and a
full queue (3) with `refused`, and makes no commit (`queue/` rides along with the next one).

**Sources and offers.** `sources add` stores UTF-8 text only and refuses a link (`refused`); names
are sanitized (`--file -` is named like a pasted source), get `.txt` unless they end `.txt`, `.md`
or `.eml`, and get `-2`, `-3` on a clash.
`audit-dir` makes `<scratch_root>/audit/<piece id>-*/`, removing that piece's older ones. An offers
`--scope` is `session`, `piece:<id>` (kept in the piece's `offers`), or any other label
(`preset:<id>`, `genre:<label>`), kept for good in `drafts/offers.json`. `session` matches
`CLAUDE_CODE_SESSION_ID` (or `CLAUDE_SESSION_ID`), which Claude Code 2.1.345 sets for the Bash tool;
without one, a session record holds for 4 hours. `record` always prints `{"shown": true}`.

**Commands for the skill.** SKILL.md's `allowed-tools` can pre-approve the plugin's scripts but not
git or Read inside the profile, whose path comes from user config, so the skill commits with
`profile commit` and looks at samples, the negative control, the character rules and setup progress
through `samples list`, `negatives show`, `charset show` and `setup status`. `negatives show` frames
the text as data because the negative is model output: a fresh random code per call, never split
into parts.

`detect` also deletes a leftover `<profile>.tmp/` and reports `cleaned_tmp`. `self_test_due` comes
from `gooder.judge.selftest_due`, which compares `judge.json` with `claude --version` and the
AGENTS.md plugin config hash.

## judge.sh

`judge.sh <mode> --profile DIR [options]`. All modes run isolated `claude -p` calls as DESIGN.md
"Judge isolation" gives them, from a fresh `mktemp -d` directory, after the auth preflight.

| Mode | Options | Prints |
|---|---|---|
| `judge` | `--piece P --version V [--revision]` | `{"verdict": "pass"\|"fail"\|"invalid"\|"skipped"\|"budget-spent", "gap": float\|null, "round": n, "valid": n, "calls_left": n, "fixes": [{"phrase", "problem"}], "best_version": id\|null, "reason": text\|null}` |
| `audit` | `--piece P --version V [--claims FILE [--revision]]` | `{"status": "audited"\|"unaudited", "claims": [{"claim", "source", "supported": "yes"\|"no"\|"partial", "note"}], "reaudits_left": n, "reason": text\|null}` |
| `rewrite` | `[--source SAMPLE_ID]` | `{"negative": "shared", "model": text}`; writes `negatives/shared.md`; after a failed call (`claude-failed`) it answers `refused` without a model call until the CLI version changes |
| `selftest` | `[--force]` | `{"result": "pass"\|"fail"\|"inconclusive"\|"error", "reason": text\|null, "disallowed_tools": [...], "disabled_plugins": [...]}`; writes `judge.json` |

The judge's tier comes from the piece state. Lineup, excerpt, masking, validity, aggregation and
budgets follow DESIGN.md "Humanize"; fixes come back unmasked and only for the draft. `judge`,
`audit` and `rewrite` run the self-test first when it's due; `judge` reports `skipped` (and `audit`
`unaudited`) with the reason when isolation hasn't passed, there is no `negatives/shared.md` yet
(SKILL.md runs `rewrite`, then judges), or no original is free for the human control. `audit
--claims FILE` is a batched re-audit; FILE is a list of claim strings (or `{"claim"}` objects).
Re-audits allow one per piece plus, with `--revision`, one per revision version. `selftest`
without `--force` returns the stored result when the self-test isn't due; an `error` result (API
or network failure) leaves `result`, `cli_version` and `inconclusive_runs` in `judge.json` as they
were and sets `error`; so does a temp folder that can't be made. Calls are booked in the
piece's ledger and saved before they start; a call that never started (no folder or process) is
refunded, and `judge` reports `skipped` when none started. Reasons are built from result subtypes,
exit codes and API error statuses, never from the call's own output. Each call times out after
`CALL_TIMEOUT` (120 s; audits `AUDIT_TIMEOUT`, 300 s). On SIGTERM or SIGINT, `judge.sh` kills its
calls, removes their folders and prints one `interrupted` error line. Call folders go under TMPDIR
(or /tmp when TMPDIR is inside a Claude Code session temp), else under the scratch root. The judge
model, pass gap and judges per round live in `gooder/judge/config.py`, the pass rule in
`gooder/judge/scoring.py`.

**Judge prompt and schemas** live in `gooder/judge/prompts.py`. The judge schema is
`{"samples": [{"sample": "A"|"B"|"C", "p_ai": 0-100, "fixes": [{"phrase", "problem"}] (max 3)}]}`.
The audit schema is `{"claims": [{"claim", "source", "supported", "note"}]}`. The rewrite schema is
`{"text": string}`. The self-test probe schema is `{"answer": string}`.

## Guard scripts

| Script | Usage | Prints |
|---|---|---|
| `charset_guard.py` | `--profile DIR --each FILE...` | `{"files": [{"path", ...}]}`, each entry the single-file output below for that file, with no original or quoted sources |
| `charset_guard.py` | `--profile DIR [--original FILE] [--quoted-source FILE]... TEXT_FILE` | `{"pass": bool, "banned": [{"char", "codepoint", "line", "col", "sentence", "person_authored": bool}], "warned": n}`; uses the template's rules when the profile has no `charset.json` |
| `scan_injection.py` | `FILE ...` | `{"flags": [{"file", "offset", "length", "level": "high"\|"low", "kind", "excerpt"}]}`; `excerpt` at most 80 characters |
| `style_guard.py compute` | `--profile DIR` | `{"presets": [ids], "windows": {id: n}}`; writes `style.json`, keeping `avoid` |
| `style_guard.py check` | `--profile DIR --text FILE --source ID [--genre G --audience A --register R] [--preset ID]` | `{"words": n, "hints": [{"feature", "value", "range"}], "avoid_hits": [{"phrase", "sentence"}]}` |
| `style_guard.py fixes` | `--profile DIR --text FILE --source ID --fixes FILE [--genre G --audience A --register R] [--preset ID] [--piece P]` | `{"accepted": [indexes], "rejected": [{"index", "rule"}], "range_log": [...]}` |

`--source ID` is a preset id or `corpus`; a preset missing from `style.json` uses the corpus entry.
The request flags pick the avoid items that apply; without them only unqualified items do.
`--preset ID` takes the avoid items from that preset's list instead of the source's, so a register
voice source (`--source corpus`) in a preset's genre keeps the vocabulary and ranges from the corpus
and the avoid list from the piece's primary preset. Fixes files are `[{"phrase", "replacement"}]`. `compute`'s
`windows` also has a `corpus` key. A rejected fix's `rule` is `avoid`, `filler`, `intensifier`,
`hedge`, `punct`, `contraction`, `not-found` or `ambiguous` (its phrase doesn't occur exactly once),
`overlap` (its span overlaps a fix with a smaller shift) or `together` (dropped when the accepted set
failed together). Each `range_log` entry is `{"index", "phrase", "replacement", "source",
"features": [{"feature", "before", "after", "range"}]}`. With `--piece P`, `fixes` appends this run's
entries to the piece state's top-level `range_log` (DESIGN.md "Stages": the evidence for open
question 4).

`charset_guard.py`: text files are UTF-8. `codepoint` is `U+XXXX`; `line` and `col` are 1-based and
count characters; `sentence` is the 1-based index of the sentence holding the character, as
`gooder.charset.sentence_starts` splits the text (terminal punctuation, blank lines, list items, and
lines of 4 words or fewer, like greetings and sign-offs). Occurrences exempt as quoted spans are left
out. `pass` is false when any listed occurrence isn't person-authored. `warned` counts the non-exempt
warned occurrences.

`scan_injection.py`: `file` is the path as given. `offset` and `length` count characters of the
file's UTF-8 text with line endings normalized to `\n`. `kind` is `role-marker`, `ai-instruction` or
`hidden-unicode` (high), or `command-syntax` or `imperative` (low). A role marker's span is its line,
and an AI instruction's or imperative's span is its sentence, so a span left out of a diff takes the
whole instruction. Low flags inside a high span are dropped.

## Tests

- `python3 -m unittest discover -s tests -t .` runs everything; no test calls a model or the network.
- `tests/support/harness.py` gives a temp profile, a temp project, and `run_script(name, *args)`
  with `GOODER_CLAUDE` pointing at the fake.
- `tests/support/fake_claude.py` replays recorded stream-json from `tests/fixtures/claude/` chosen
  by the rules in its `FIXTURES` table (argv patterns), and logs each call's argv, cwd, chosen
  environment variables and stdin to `$FAKE_CLAUDE_LOG` for assertions. `FAKE_CLAUDE_SCRIPT` can
  name a JSON file listing fixtures to return in order.
- Fixtures are real runs on Claude Code 2.1.345 with synthetic text (`tests/fixtures/claude/README.md`
  says how each was recorded). Never record a run on the owner's writing.
- `pyright` (config in the monorepo root's `pyrightconfig.json`) must report no errors.
