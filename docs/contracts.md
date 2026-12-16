# Script contracts (v1)

What every script in `skills/gooder-writing/scripts/` accepts and prints, and the shape of every file
two scripts share. `DESIGN.md` says what the skill does; this file says how the pieces talk. A
builder works only from this file, `DESIGN.md` and the code in `scripts/gooder/`. Change a contract
here first, in the same commit as the code.

## Conventions

- **Python 3.9+ (the version macOS ships), standard library only**, plus git and the `claude` CLI. No third-party imports.
- **Layout.** `state.py` is a thin dispatcher over the `gooder` package. `judge.sh` is
  `exec python3 -m gooder.judge "$@"` with `scripts/` on `PYTHONPATH`. The four guard scripts are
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
  `missing-tool`, `not-implemented`, `refused`. Add new ones here.
- **Writes.** Every write under the profile goes through `gooder.store` (atomic temp file plus
  `os.replace`, refusing any path that resolves outside the profile). This is what DESIGN.md means by
  "goes through `state.py`". No script writes anywhere under `${CLAUDE_PLUGIN_ROOT}`.
- **Commits.** Only `gooder.store.commit` runs `git commit`, with a one-line message. `drafts/` and
  `.intake/` are untracked (the template's `.gitignore`).
- **Text in, text out.** Text passes between the model and scripts as files, never as arguments:
  the model writes a file with its own tools only in the project or the session scratch area, and
  scripts print text for the model to copy. `{old, new}` pairs are a JSON file: `[{"old": "...",
  "new": "..."}]`; each `old` must occur exactly once in the current text, applied in order.
- **Time** is UTC ISO 8601 with seconds (`2026-12-15T20:41:07Z`). **Hashes** are hex SHA-256 of the
  UTF-8 text with line endings normalized to `\n` and trailing whitespace dropped.
- **Scratch** (working copies, audit dirs) lives in `gooder.paths.scratch_root()`, a per-user folder
  under `$GOODER_SCRATCH`, `$TMPDIR` or `/tmp`, created with mode 0700 and refused if another user
  owns it or it isn't private.
- **The `claude` binary** is `$GOODER_CLAUDE` if set, else `claude` on `PATH`. Tests point it at
  `tests/support/fake_claude.py`.
- **Subprocesses** always get stdin explicitly (`input=` or `subprocess.DEVNULL`), never the
  caller's: a child that reads an inherited stdin can hang or take stray input.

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
  drafts/               untracked
    index.json
    <piece id>/state.json
    <piece id>/v<n>.md         the clean copy shown to the person
    <piece id>/.private/v<n>.md  copy only state.py writes; the edited-in-place baseline
    <piece id>/input.md        a refine piece's original input
    <piece id>/sources/        sources the person gave, as text
    finals/<version id>.md     kept finals (v1), outside pruning
    finals/<version id>.baseline.md
  .intake/<run id>/     untracked staging for setup and adding samples
```

### Front matter (samples, queue, negatives)

A file starts with `---\n`, then one `key: value` per line, then `---\n`, then the body. Values are
JSON scalars (`"text"`, `true`, `false`, `null`, numbers) or a bare word matching
`[A-Za-z0-9_.-]+`, read as a string. No nesting, lists or multi-line values. `gooder.frontmatter`
parses and writes this subset and rejects anything else.

**Sample** (`samples/<id>.md`), body = the cleaned text exactly as the person wrote it:

| key | type | notes |
|---|---|---|
| `id` | slug | `[a-z0-9-]+`, unique, equals the file stem |
| `date` | string or null | `YYYY-MM-DD` or `YYYY-MM` or `YYYY` |
| `provenance` | `original` or `assisted` | |
| `source` | string | |
| `converts` | bool | |
| `register` | `casual`, `neutral`, `formal` | |
| `audience` | `self`, `friend`, `peer`, `superior`, `public`, `unknown` | |
| `length` | `short`, `medium`, `long` | computed from the body: < 150, 150-600, > 600 words |
| `genre` | string | lowercase label; in v1 the cell |
| `why` | string | one line |
| `refine_only` | bool | optional; `true` keeps it out of human controls (a kept refine original) |
| `signoff` | string | optional; the closing and name exactly as the body has them (line breaks as `\n`), from the tag pass |

**Queue item** (`queue/<id>.md`): `id`, `piece`, `kept_at`, `provenance` (always `original`),
`source`, `converts`, `genre`, `register`. Body = the stored refine input.

**Negative control** (`negatives/shared.md`): `id: shared`, `provenance: generated`,
`source_sample`, `model`, `cli_version`, `built_at`. Body = the rewrite.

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
fewer than 10 windows measure it (`contraction_rate` needs a contractible spot). Marks are named:
`period`, `comma`, `semicolon`, `colon`, `question`, `exclamation`, `parenthesis`, `quote`,
`em_dash`, `en_dash`, `spaced_hyphen`, `ellipsis`, `slash`, `ampersand`. `vocab` has `fillers`,
`intensifiers`, `hedges` and `punct` (mark names), each a sorted list. `contraction_habit` is
`contracted`, `expanded` or null. `thin` marks a preset with fewer than 3 originals; the guard uses
the corpus's sets for it. `avoid.base` holds base voice's items and `avoid.presets[id]` that
preset's own; a check against a preset uses both. `style_guard.py` resolves the list by the rule above
(`gooder.style.resolve_avoid`). `compute` carries the block through unchanged; `voice state` and
`voice forget` write it.

### judge.json

```json
{"cli_version": "2.1.345", "result": "pass", "inconclusive_runs": 0, "tested_at": "...",
 "disallowed_tools": [], "disabled_plugins": ["gooder-writing@gooder-writing"],
 "agents_md_config_hash": "<hash or null>", "rewrite_model": "claude-opus-5-5", "error": null,
 "isolated_agents": ["claude", "Explore", "general-purpose", "Plan", "web-fetch"]}
```

`result` is `pass`, `fail`, `inconclusive` or null (never run). `isolated_agents` is the agent list
the passing isolated probe's init event reported. The init event names agents without saying which
are built in, so every later isolated call's `agents` must be a subset of this list.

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
  "range_log": [], "offers": {}
}
```

`lineup`, once chosen: `{"human_control": {"id": "s-07", "text": "..."}, "negative": {"id":
"shared", "text": "..."}, "excerpt": {"version": "...", "start": 0, "end": 812}}`. Each judge round
records `{"version", "judges": [{"order": "DHN", "p_ai": {"draft": 40, "human": 22, "negative":
81}, "valid": true, "fixes": [...]}], "gap": 18.0}`.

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

`{"step": <last completed step>, "run": "<intake run id or null>", "data": {...}}`. `data` holds what
a resumed step needs (proposed presets, confirmed charset rules); each `setup checkpoint --data FILE`
merges the file's top-level keys into it. `setup collect` sets `run` while setup is running.

### Intake runs and the tags file

`setup collect` stages each usable file's text under `.intake/<run>/files/` and lists them in
`.intake/<run>/manifest.json`. An `.eml` gives its plain-text body, decoded strictly (no or an ASCII
or Latin-1 declared charset tries UTF-8, then cp1252; any other tries it, then UTF-8; else the file
is unreadable) and unflowed when `format=flowed`. Kept refine originals in
`queue/` are staged first, named `queue/<id>`, outside the intake caps. A file is `rejected` when its
text equals a sample's or an earlier file's, or matches a stored draft by the learn match threshold
without matching a refine input better. `setup finish` deletes `.intake/`.

`samples add --tags FILE` takes a JSON list with one object per staged file: `{"name", "drop":
true}` to leave it out, else `name`, `date` (optional; defaults to an email's Date), `provenance`,
`source`, `converts`, `register`, `audience`, `genre`, `why` and optional `signoff` (must appear in
the text). `id` and `length` are computed. A queue item's `provenance`, `source` and `converts` come
from the queue file, and its `genre` and `register` unless the entry gives them. Problems with any
entry fail the whole add, listing all of them. During setup, adding a run again replaces the samples the
run added before, so corrections from the tag pass re-run the same command; outside setup, add
deletes the run's `.intake/` folder, so confirm the tags first. Queue files are deleted once added,
dropped or skipped (a skipped one's reason says so).

## state.py

`state.py <command> [<subcommand>] --profile DIR [options]`.

| Command | Options | Prints |
|---|---|---|
| `detect` | | `{"state": "fresh"\|"resume"\|"ready", "resume_step": int\|null, "cleaned_tmp": bool, "edited_drafts": [version ids], "missing_tools": [names], "self_test_due": bool, "allow_rule": bool\|null, "queue": int}` |
| `refs print NAME` | `pipeline`, `humanize`, `verify`, `setup`, `learn` | *text* |
| `setup init` | | `{"profile": path}` (step 0; refuses a non-empty folder with `refused`; `charset.json` is left to step 10) |
| `setup checkpoint` | `--step N [--data FILE]` | `{"step": N}`, writes `.setup-state` and commits; N is 0-11 |
| `setup finish` | | `{}`; deletes `.setup-state` and `.intake/`, and commits |
| `setup collect` | `--folder DIR [--max-files 40 --max-words 30000]` | `{"run": id, "files": [{"name", "words", "status": "ok"\|"unreadable"\|"over-intake"\|"rejected", "reason", "path"}]}`; `path` is the staged text for `ok` files, else null |
| `samples print` | `--run ID \| --ids a,b [--page N]` | *text*: samples in data blocks framed as `pick` frames them (`=== SAMPLE <id or "name"> [<code>] BEGIN: ... ===` to `=== SAMPLE <id or "name"> [<code>] END ===`, a fresh random code per call, a sample too long for one page split into parts), paged under 25,000 characters, last line `[page N of M]` |
| `samples add` | `--run ID --tags FILE` | `{"added": [ids], "dropped": [names], "skipped": [{"name", "reason"}], "label_hints": [{"label", "like": [labels]}]}`; skipped are duplicates and drafts found after cleaning; label hints are likely-duplicate genre labels |
| `samples labels` | | `{"genres": [labels]}` from samples, index, voice qualifiers |
| `samples info ID` | | `{"id", "tags": {...}, "why", "path"}` |
| `presets derive` | | `{"presets": [{"id", "name", "cells", "originals": n, "thin", "registers", "observed_signoffs": {register: text}, "new": bool, "new_cells"}]}`; keeps existing presets and adds unowned cells |
| `presets write` | `--file FILE` (JSON list of `presets.md` entries) | `{"presets": [ids]}`; validates every cell has one owner (`invalid-file`) and refuses a preset under the merge threshold unless it is the only one (`refused`); an omitted `signoffs`, `structure` or `length_target` keeps the current value; sign-offs only for registers the preset has originals in; after setup, existing presets may only gain unowned cells and new presets may be added (`refused` otherwise); no commit |
| `presets show` | | *text* |
| `voice show` | `[--preset ID]` | *text*: base voice plus the preset's section |
| `voice write-derived` | `--file FILE` | `{"entries": n, "suppressed": n}`; replaces derived entries in the sections the file names, keeps learned and stated, drops traits an unqualified `not` entry suppresses |
| `voice state` | `--file FILE` (one entry) | `{"scope": {"preset", "qualifier", "genre_new", "similar_labels"}, "overrides": [{"trait", "key", "preset", "qualifier"}], "replaced": n}`, commits |
| `voice forget` | `--key K \| --trait TEXT` | `{"removed": n, "not_entry": bool}`, commits; `not-found` when nothing matches |
| `voice dump` | | `{"entries": [{"section", "preset", "trait", "kind", "key", "evidence", "sources", ...}]}` |
| `charset write` | `--file FILE` | `{}`, commits |
| `pick` | `--genre G --register R --audience A --words N` | *text*: first line JSON `{"ok": true, "genre", "new_label", "primary_preset", "voice_source", "low_confidence", "ids", "signoff": {"text", "from", "closing", "name"}, "length", "avoid": [phrases]}`, then the samples in data blocks within the sample excerpt cap |
| `piece new` | `--posture P --genre G --register R --audience A --context-key K [--named-file F] [--input FILE]` | `{"piece": id}` |
| `piece show` | `ID` | the piece state as JSON |
| `piece find` | `[--context-key K] [--text FILE]` | `{"candidates": [{"piece", "context_key", "score"}]}` |
| `working new` | `--piece P [--from-version V \| --from-file F]` | `{"path": working copy path}` (outside the profile and project) |
| `working apply` | `--piece P --pairs FILE` | `{"applied": n, "failed": [{"index", "code"}]}` |
| `working show` | `--piece P` | *text* |
| `version save` | `--piece P [--parent V]` | `{"version": id, "path": clean copy path}` |
| `version show` | `V` | *text* |
| `version pair` | `V --file F` | `{"mode": "edit", "old", "new"}` or `{"mode": "write", "text"}` |
| `share` | `--piece P --version V` | `{"rewritten_share": float}` against the refine input |
| `learn match` | `--text FILE` | `{"match": {"version", "piece", "score"} \| null, "is_refine_input": bool}` |
| `learn keep` | `--version V --text FILE --source S --converts BOOL --register R` | `{"kept": version id, "first": bool}` |
| `queue keep` | `--piece P --source S` | `{"queued": id, "size": n}` |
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
preset owns the genre or no original anywhere is in the request's register. `signoff.text` is the
D4 winner among stated and learned `signoff:` entries, else the primary preset's for the register
(else its most common register's), with `from` `stated`, `learned` or `preset`; `closing` and
`name` are winning part-only entries for the drafter to apply, null when a stated full sign-off
beats them. `length` is the winning stated `length:` value or null. `avoid` is the sorted list of
phrases the request must avoid, resolved by `voice.md` precedence. Each data block is
`=== SAMPLE <id> [<tag>] BEGIN: ... ===`, the text, then `=== SAMPLE <id> [<tag>] END ===`, with
`<tag>` random per call. The D5 samples count looks only at the voice source's originals that aren't
`refine_only` (the possible human controls), and the last of those is never picked, so a human
control stays free; `refine_only` originals may be picked.

`detect` also deletes a leftover `<profile>.tmp/` and reports `cleaned_tmp`. `self_test_due` comes
from `gooder.judge.selftest_due`, which compares `judge.json` with `claude --version` and the
AGENTS.md plugin config hash.

## judge.sh

`judge.sh <mode> --profile DIR [options]`. All modes run isolated `claude -p` calls as DESIGN.md
"Judge isolation" gives them, from a fresh `mktemp -d` directory, after the auth preflight.

| Mode | Options | Prints |
|---|---|---|
| `judge` | `--piece P --version V [--revision]` | `{"verdict": "pass"\|"fail"\|"invalid"\|"skipped"\|"budget-spent", "gap": float\|null, "round": n, "valid": n, "calls_left": n, "fixes": [{"phrase", "problem"}], "best_version": id\|null, "reason": text\|null}` |
| `audit` | `--piece P --version V [--claims FILE]` | `{"status": "audited"\|"unaudited", "claims": [{"claim", "source", "supported": "yes"\|"no"\|"partial", "note"}], "reaudits_left": n, "reason": text\|null}` |
| `rewrite` | `[--source SAMPLE_ID]` | `{"negative": "shared", "model": text}`; writes `negatives/shared.md` |
| `selftest` | `[--force]` | `{"result": "pass"\|"fail"\|"inconclusive"\|"error", "reason": text\|null, "disallowed_tools": [...], "disabled_plugins": [...]}`; writes `judge.json` |

The judge's tier comes from the piece state. Lineup, excerpt, masking, validity, aggregation and
budgets follow DESIGN.md "Humanize"; fixes come back unmasked and only for the draft.

**Judge prompt and schemas** live in `gooder/judge/prompts.py`. The judge schema is
`{"samples": [{"sample": "A"|"B"|"C", "p_ai": 0-100, "fixes": [{"phrase", "problem"}] (max 3)}]}`.
The audit schema is `{"claims": [{"claim", "source", "supported", "note"}]}`. The rewrite schema is
`{"text": string}`. The self-test probe schema is `{"answer": string}`.

## Guard scripts

| Script | Usage | Prints |
|---|---|---|
| `charset_guard.py` | `--profile DIR [--original FILE] [--quoted-source FILE ...] TEXT_FILE` | `{"pass": bool, "banned": [{"char", "codepoint", "line", "col", "sentence", "person_authored": bool}], "warned": n}`; uses the template's rules when the profile has no `charset.json` |
| `scan_injection.py` | `FILE ...` | `{"flags": [{"file", "offset", "length", "level": "high"\|"low", "kind", "excerpt"}]}`; `excerpt` at most 80 characters |
| `clean_sample.py` | `--in FILE --out FILE` | `{"removed": {"quoted": n, "forwarded": n, "signature": n}, "words_before": n, "words_after": n}` |
| `style_guard.py compute` | `--profile DIR` | `{"presets": [ids], "windows": {id: n}}`; writes `style.json`, keeping `avoid` |
| `style_guard.py check` | `--profile DIR --text FILE --source ID [--genre G --audience A --register R]` | `{"hints": [{"feature", "value", "range"}], "avoid_hits": [{"phrase", "sentence"}]}` |
| `style_guard.py fixes` | `--profile DIR --text FILE --source ID --fixes FILE [--genre G --audience A --register R]` | `{"accepted": [indexes], "rejected": [{"index", "rule"}], "range_log": [...]}` |

`--source ID` is a preset id or `corpus`; a preset missing from `style.json` uses the corpus entry.
The request flags pick the avoid items that apply; without them only unqualified items do. Fixes files are `[{"phrase", "replacement"}]`. `compute`'s
`windows` also has a `corpus` key. A rejected fix's `rule` is `avoid`, `filler`, `intensifier`,
`hedge`, `punct`, `contraction`, `not-found` or `ambiguous` (its phrase doesn't occur exactly once),
`overlap` (its span overlaps a fix with a smaller shift) or `together` (dropped when the accepted set
failed together). Each `range_log` entry is `{"index", "phrase", "replacement", "source",
"features": [{"feature", "before", "after", "range"}]}`.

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
- `pyright` (config in `pyrightconfig.json`) must report no errors.
